import csv
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx


E164_PATTERN = re.compile(r"^\+[1-9]\d{6,14}$")
BOLNA_BASE_URL = "https://api.bolna.ai"


class BolnaService:
    """Server-side Bolna Voice AI integration & teacher student roster provider."""

    def __init__(self) -> None:
        self.base_dir = Path(__file__).resolve().parent.parent
        self.calls_store_path = self.base_dir / "bolna_calls.json"
        self._calls: Dict[str, Dict[str, Any]] = self._load_calls()

    def _get_api_key(self) -> str:
        return (os.getenv("BOLNA_API_KEY") or "").strip()

    def _get_agent_id(self) -> str:
        return (os.getenv("BOLNA_AGENT_ID") or "").strip()

    def is_configured(self) -> bool:
        return bool(self._get_api_key() and self._get_agent_id())

    def _load_calls(self) -> Dict[str, Dict[str, Any]]:
        if self.calls_store_path.exists():
            try:
                return json.loads(self.calls_store_path.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_calls(self) -> None:
        try:
            self.calls_store_path.write_text(
                json.dumps(self._calls, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _assets_dir(self) -> Optional[Path]:
        candidates = [
            self.base_dir.parent / "app" / "src" / "main" / "assets",
            self.base_dir.parent.parent / "edusuccess_synthetic_data",
        ]
        for path in candidates:
            if (path / "students.csv").exists():
                return path
        return None

    @staticmethod
    def _default_phone_e164(student_id: str) -> str:
        digits = "".join(ch for ch in student_id if ch.isdigit()) or "1"
        num = int(digits) % 10000
        return f"+91980000{num:04d}"

    def list_students(self, class_id: Optional[str] = None) -> List[Dict[str, Any]]:
        assets_dir = self._assets_dir()
        if not assets_dir:
            return []

        features_by_id: Dict[str, Dict[str, str]] = {}
        features_path = assets_dir / "student_risk_features.csv"
        if features_path.exists():
            with features_path.open("r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    features_by_id[row.get("student_id", "")] = row

        latest_call_by_student: Dict[str, Dict[str, Any]] = {}
        for call in self._calls.values():
            sid = call.get("student_id", "")
            prev = latest_call_by_student.get(sid)
            if not prev or call.get("updated_at", "") >= prev.get("updated_at", ""):
                latest_call_by_student[sid] = call

        students: List[Dict[str, Any]] = []
        with (assets_dir / "students.csv").open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                sid = row.get("student_id", "").strip()
                cls_id = row.get("class_id", "").strip()
                if class_id and class_id != "All" and cls_id != class_id:
                    continue

                feat = features_by_id.get(sid, {})
                attendance_pct = float(feat.get("attendance_pct") or 0.0)
                academic_score = float(feat.get("avg_assignment_score_pct") or 0.0)
                latest_call = latest_call_by_student.get(sid)

                students.append(
                    {
                        "student_id": sid,
                        "name": row.get("name", "").strip(),
                        "roll_no": row.get("roll_no", "").strip(),
                        "class_id": cls_id,
                        "grade": row.get("grade", "").strip(),
                        "attendance_pct": round(attendance_pct, 1),
                        "academic_score": round(academic_score, 1),
                        "phone": self._default_phone_e164(sid),
                        "concept_id": "C05",
                        "latest_execution_id": latest_call.get("execution_id") if latest_call else None,
                        "latest_call_status": latest_call.get("status") if latest_call else None,
                    }
                )
        return students

    @staticmethod
    def normalize_status(raw_status: Optional[str]) -> str:
        s = (raw_status or "queued").strip().lower().replace("_", "-")
        if s in {"queued", "initiated", "created", "pending"}:
            return "queued"
        if s in {"ringing"}:
            return "ringing"
        if s in {"in-progress", "in progress", "ongoing", "answered", "active"}:
            return "in-progress"
        if s in {"completed", "done", "ended", "finished"}:
            return "completed"
        return s

    async def call_student(
        self,
        student_id: str,
        student_name: str,
        phone: str,
        concept_id: str,
    ) -> Dict[str, Any]:
        api_key = self._get_api_key()
        agent_id = self._get_agent_id()
        if not api_key or not agent_id:
            raise RuntimeError("BOLNA_API_KEY and BOLNA_AGENT_ID must be configured in .env")

        phone_clean = phone.strip()
        if not E164_PATTERN.match(phone_clean):
            raise ValueError("Student phone must be in E.164 format (e.g. +919876543210)")

        payload = {
            "agent_id": agent_id,
            "recipient_phone_number": phone_clean,
            "user_data": {
                "student_id": student_id,
                "student_name": student_name,
                "concept_id": concept_id,
            },
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(f"{BOLNA_BASE_URL}/call", json=payload, headers=headers)

        if resp.status_code >= 400:
            raise RuntimeError(f"Bolna API error ({resp.status_code}): {resp.text}")

        data = resp.json() if resp.content else {}
        execution_id = (
            data.get("execution_id")
            or data.get("id")
            or data.get("run_id")
            or ""
        )
        if not execution_id:
            raise RuntimeError(f"Bolna API did not return execution_id: {data}")

        status = self.normalize_status(data.get("status") or "queued")
        now = datetime.now(timezone.utc).isoformat()
        record = {
            "execution_id": execution_id,
            "student_id": student_id,
            "student_name": student_name,
            "concept_id": concept_id,
            "phone": phone_clean,
            "status": status,
            "raw_status": data.get("status") or "queued",
            "created_at": now,
            "updated_at": now,
        }
        self._calls[execution_id] = record
        self._save_calls()
        return record

    async def get_call_status(self, execution_id: str) -> Dict[str, Any]:
        api_key = self._get_api_key()
        if not api_key:
            raise RuntimeError("BOLNA_API_KEY must be configured in .env")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{BOLNA_BASE_URL}/executions/{execution_id}", headers=headers)

        if resp.status_code >= 400:
            raise RuntimeError(f"Bolna status API error ({resp.status_code}): {resp.text}")

        data = resp.json() if resp.content else {}
        raw_status = data.get("status") or "queued"
        status = self.normalize_status(raw_status)
        now = datetime.now(timezone.utc).isoformat()

        record = self._calls.get(execution_id, {"execution_id": execution_id})
        record["status"] = status
        record["raw_status"] = raw_status
        record["updated_at"] = now
        self._calls[execution_id] = record
        self._save_calls()
        return record


bolna_service = BolnaService()
