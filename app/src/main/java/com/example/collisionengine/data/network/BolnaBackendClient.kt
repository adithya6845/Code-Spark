package com.example.collisionengine.data.network

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

data class TeacherStudentItem(
    val studentId: String,
    val name: String,
    val rollNo: String,
    val classId: String,
    val grade: String,
    val attendancePct: Float,
    val academicScore: Float,
    val phoneE164: String,
    val conceptId: String,
    val latestExecutionId: String? = null,
    val latestCallStatus: String? = null
)

data class BolnaCallResult(
    val executionId: String,
    val status: String,
    val studentId: String,
    val studentName: String,
    val conceptId: String,
    val phone: String
)

object BolnaBackendClient {
    private const val PREFS_NAME = "bolna_backend_prefs"
    private const val KEY_BACKEND_URL = "backend_base_url"
    private const val DEFAULT_BACKEND_URL = "http://10.0.2.2:8000"

    fun getBackendUrl(context: Context): String {
        val saved = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getString(KEY_BACKEND_URL, null)?.trim()?.trimEnd('/')
        return if (!saved.isNullOrBlank()) saved else DEFAULT_BACKEND_URL
    }

    fun saveBackendUrl(context: Context, url: String) {
        val cleaned = url.trim().trimEnd('/')
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE).edit().apply {
            if (cleaned.isNotBlank()) putString(KEY_BACKEND_URL, cleaned) else remove(KEY_BACKEND_URL)
            apply()
        }
    }

    suspend fun fetchTeacherStudents(
        context: Context,
        userRole: String,
        classId: String? = null
    ): Result<List<TeacherStudentItem>> = withContext(Dispatchers.IO) {
        try {
            val baseUrl = getBackendUrl(context)
            val query = if (!classId.isNullOrBlank() && classId != "All") "?class_id=$classId" else ""
            val url = URL("$baseUrl/api/teacher/students$query")
            val conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                setRequestProperty("X-User-Role", userRole)
                setRequestProperty("Accept", "application/json")
                connectTimeout = 5000
                readTimeout = 8000
            }

            val code = conn.responseCode
            val body = if (code in 200..299) {
                conn.inputStream.bufferedReader().use { it.readText() }
            } else {
                conn.errorStream?.bufferedReader()?.use { it.readText() } ?: "HTTP $code"
            }

            if (code == 403) {
                return@withContext Result.failure(SecurityException("Access denied (403): Teacher role required."))
            }
            if (code !in 200..299) {
                return@withContext Result.failure(IllegalStateException("Backend error ($code): $body"))
            }

            val json = JSONObject(body)
            val arr = json.optJSONArray("students")
            val items = mutableListOf<TeacherStudentItem>()
            if (arr != null) {
                for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    items.add(
                        TeacherStudentItem(
                            studentId = o.optString("student_id"),
                            name = o.optString("name"),
                            rollNo = o.optString("roll_no"),
                            classId = o.optString("class_id"),
                            grade = o.optString("grade"),
                            attendancePct = o.optDouble("attendance_pct", 0.0).toFloat(),
                            academicScore = o.optDouble("academic_score", 0.0).toFloat(),
                            phoneE164 = o.optString("phone"),
                            conceptId = o.optString("concept_id", "C05"),
                            latestExecutionId = o.optString("latest_execution_id").takeIf { it.isNotBlank() && it != "null" },
                            latestCallStatus = o.optString("latest_call_status").takeIf { it.isNotBlank() && it != "null" }
                        )
                    )
                }
            }
            Result.success(items)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun callStudent(
        context: Context,
        userRole: String,
        studentId: String,
        studentName: String,
        phoneE164: String,
        conceptId: String
    ): Result<BolnaCallResult> = withContext(Dispatchers.IO) {
        try {
            val baseUrl = getBackendUrl(context)
            val url = URL("$baseUrl/api/teacher/call-student")
            val conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                setRequestProperty("X-User-Role", userRole)
                setRequestProperty("Content-Type", "application/json")
                setRequestProperty("Accept", "application/json")
                connectTimeout = 8000
                readTimeout = 20000
                doOutput = true
            }

            val payload = JSONObject().apply {
                put("student_id", studentId)
                put("student_name", studentName)
                put("phone", phoneE164.trim())
                put("concept_id", conceptId.trim())
            }
            OutputStreamWriter(conn.outputStream).use { it.write(payload.toString()) }

            val code = conn.responseCode
            val body = if (code in 200..299) {
                conn.inputStream.bufferedReader().use { it.readText() }
            } else {
                conn.errorStream?.bufferedReader()?.use { it.readText() } ?: "HTTP $code"
            }

            if (code == 403) {
                return@withContext Result.failure(SecurityException("Access denied (403): Teacher role required."))
            }
            if (code !in 200..299) {
                val detail = runCatching { JSONObject(body).optString("detail") }.getOrNull()
                return@withContext Result.failure(IllegalStateException(detail?.takeIf { it.isNotBlank() } ?: body))
            }

            val json = JSONObject(body)
            val executionId = json.optString("execution_id")
            val callStatus = json.optString("call_status", "queued")
            Result.success(
                BolnaCallResult(
                    executionId = executionId,
                    status = callStatus,
                    studentId = studentId,
                    studentName = studentName,
                    conceptId = conceptId,
                    phone = phoneE164.trim()
                )
            )
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun getCallStatus(
        context: Context,
        userRole: String,
        executionId: String
    ): Result<String> = withContext(Dispatchers.IO) {
        try {
            val baseUrl = getBackendUrl(context)
            val url = URL("$baseUrl/api/teacher/call-status/$executionId")
            val conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                setRequestProperty("X-User-Role", userRole)
                setRequestProperty("Accept", "application/json")
                connectTimeout = 5000
                readTimeout = 10000
            }

            val code = conn.responseCode
            val body = if (code in 200..299) {
                conn.inputStream.bufferedReader().use { it.readText() }
            } else {
                conn.errorStream?.bufferedReader()?.use { it.readText() } ?: "HTTP $code"
            }

            if (code !in 200..299) {
                return@withContext Result.failure(IllegalStateException("Status error ($code): $body"))
            }

            val json = JSONObject(body)
            val status = json.optString("call_status", "queued")
            Result.success(status)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }
}
