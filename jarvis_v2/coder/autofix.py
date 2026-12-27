"""Autonomous code execution, traceback diagnosis, package installation, and self-healing."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from jarvis.llm import LLMRouter

PY_FILE_RE = re.compile(r'File "([^"]+\.py)", line (\d+)')
JS_FILE_RE = re.compile(r'([A-Za-z]:\\[^\s:()]+\.(?:js|ts|jsx|tsx)|/[^\s:()]+\.(?:js|ts|jsx|tsx)):(\d+)')
PY_MISSING_MOD_RE = re.compile(r"ModuleNotFoundError:\s+No module named ['\"]([^'\"]+)['\"]")
JS_MISSING_MOD_RE = re.compile(r"Cannot find module ['\"]([^'\"]+)['\"]")

FIX_SYSTEM_PROMPT = """You are JARVIS v2 AutoCodeFixer, an expert debugging AI.
Given a failing command, its stdout/stderr traceback, and the full content of the failing source file(s),
find the exact root cause and return ONLY a valid JSON object (no markdown fences) with this exact schema:
{
  "explanation": "Short clear description of the bug and fix",
  "fixes": [
    {
      "path": "/exact/path/to/file",
      "content": "FULL corrected file content"
    }
  ],
  "install_command": ""
}
Rules:
- Preserve all unrelated logic, imports, and comments.
- If the fix only needs installing a missing package (e.g. pip/npm), set "install_command" and leave "fixes" empty.
- Output strictly valid JSON.
"""


def _extract_json(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


class AutoCodeFixer:
    """Runs code/commands, diagnoses errors, installs missing packages, and patches files iteratively."""

    def __init__(
        self,
        router: LLMRouter,
        auto_install_packages: bool = True,
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.router = router
        self.auto_install_packages = auto_install_packages
        self.log_callback = log_callback

    def _log(self, msg: str) -> None:
        if self.log_callback:
            self.log_callback(msg)

    @staticmethod
    def _run_cmd(command: str, cwd: Optional[str] = None, timeout: int = 60) -> Dict[str, Any]:
        shell = sys.platform != "win32"
        cmd = command if shell else ["powershell", "-NoProfile", "-Command", command]
        try:
            proc = subprocess.run(
                cmd,
                cwd=cwd or None,
                shell=shell,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "returncode": proc.returncode,
                "stdout": proc.stdout[-8000:],
                "stderr": proc.stderr[-8000:],
            }
        except subprocess.TimeoutExpired:
            return {"returncode": -1, "stdout": "", "stderr": f"Timed out after {timeout}s"}
        except Exception as exc:
            return {"returncode": -1, "stdout": "", "stderr": str(exc)}

    @staticmethod
    def detect_missing_package(output: str) -> Optional[str]:
        m_py = PY_MISSING_MOD_RE.search(output)
        if m_py:
            pkg = m_py.group(1).split(".")[0]
            return f"{sys.executable} -m pip install {pkg}"
        m_js = JS_MISSING_MOD_RE.search(output)
        if m_js:
            pkg = m_js.group(1)
            if not pkg.startswith("."):
                return f"npm install {pkg}"
        return None

    @staticmethod
    def extract_candidate_files(output: str, explicit_file: Optional[str] = None, cwd: Optional[str] = None) -> List[Path]:
        found: List[Path] = []
        seen: set[str] = set()

        def add_if_exists(raw: str) -> None:
            p = Path(raw)
            if not p.is_absolute() and cwd:
                p = Path(cwd) / p
            if p.exists() and p.is_file():
                resolved = str(p.resolve())
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(p.resolve())

        if explicit_file:
            add_if_exists(explicit_file)
        for match in PY_FILE_RE.findall(output):
            add_if_exists(match[0])
        for match in JS_FILE_RE.findall(output):
            add_if_exists(match[0])
        return found[:4]

    @staticmethod
    def _backup_and_write(path: Path, new_content: str) -> None:
        if path.exists():
            bak = path.with_suffix(path.suffix + ".jarvis.bak")
            shutil.copy2(path, bak)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new_content, encoding="utf-8")

    def diagnose_and_patch(
        self,
        command: str,
        output: str,
        files: List[Path],
    ) -> Dict[str, Any]:
        file_blocks = []
        for f in files:
            try:
                content = f.read_text(encoding="utf-8", errors="replace")[:16000]
                file_blocks.append(f"=== FILE: {f} ===\n{content}")
            except Exception:
                continue

        user_prompt = (
            f"Command:\n{command}\n\n"
            f"Error Output:\n{output[:6000]}\n\n"
            f"Relevant Source Files:\n" + ("\n\n".join(file_blocks) if file_blocks else "(none found)")
        )
        resp = self.router.chat(
            messages=[
                {"role": "system", "content": FIX_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
        )
        data = _extract_json(resp.content)
        return {
            "explanation": data.get("explanation", "Applied fix"),
            "fixes": data.get("fixes", []),
            "install_command": data.get("install_command", ""),
            "provider": resp.provider,
            "model": resp.model,
        }

    def run_and_fix(
        self,
        command: str,
        file_path: Optional[str] = None,
        cwd: Optional[str] = None,
        max_attempts: int = 5,
    ) -> Dict[str, Any]:
        """Run a command/file and automatically fix errors until it succeeds or max_attempts is reached."""
        history: List[Dict[str, Any]] = []

        for attempt in range(1, max_attempts + 1):
            self._log(f"[Attempt {attempt}/{max_attempts}] Running: {command}")
            res = self._run_cmd(command, cwd=cwd)
            combined = f"{res['stdout']}\n{res['stderr']}".strip()

            if res["returncode"] == 0:
                self._log("SUCCESS! Exit code 0.")
                return {
                    "ok": True,
                    "attempts": attempt,
                    "stdout": res["stdout"],
                    "stderr": res["stderr"],
                    "history": history,
                }

            self._log(f"Failed (exit {res['returncode']}). Analyzing error...")

            # Fast path: auto-install missing package
            if self.auto_install_packages:
                install_cmd = self.detect_missing_package(combined)
                if install_cmd:
                    self._log(f"Auto-installing missing dependency: {install_cmd}")
                    inst_res = self._run_cmd(install_cmd, cwd=cwd, timeout=120)
                    history.append({"attempt": attempt, "action": "install", "command": install_cmd, "ok": inst_res["returncode"] == 0})
                    if inst_res["returncode"] == 0:
                        continue

            files = self.extract_candidate_files(combined, explicit_file=file_path, cwd=cwd)
            try:
                patch = self.diagnose_and_patch(command, combined, files)
            except Exception as exc:
                self._log(f"LLM diagnosis failed: {exc}")
                return {
                    "ok": False,
                    "attempts": attempt,
                    "error": f"LLM diagnosis failed: {exc}",
                    "last_output": combined[-3000:],
                    "history": history,
                }

            self._log(f"Fix ({patch['provider']}/{patch['model']}): {patch['explanation']}")
            applied_files: List[str] = []

            if patch.get("install_command") and self.auto_install_packages:
                ic = str(patch["install_command"]).strip()
                self._log(f"Running install command: {ic}")
                self._run_cmd(ic, cwd=cwd, timeout=120)

            for fix in patch.get("fixes") or []:
                fpath = fix.get("path")
                content = fix.get("content")
                if fpath and isinstance(content, str):
                    self._backup_and_write(Path(fpath), content)
                    applied_files.append(fpath)
                    self._log(f"Patched file (backup saved as .jarvis.bak): {fpath}")

            history.append(
                {
                    "attempt": attempt,
                    "explanation": patch["explanation"],
                    "patched_files": applied_files,
                    "install_command": patch.get("install_command", ""),
                }
            )

            if not applied_files and not patch.get("install_command"):
                return {
                    "ok": False,
                    "attempts": attempt,
                    "error": "No automated patch could be produced.",
                    "last_output": combined[-3000:],
                    "history": history,
                }

        return {
            "ok": False,
            "attempts": max_attempts,
            "error": f"Still failing after {max_attempts} auto-fix attempts.",
            "history": history,
        }

    def analyze_error_text(self, error_text: str, file_path: Optional[str] = None) -> Dict[str, Any]:
        """Diagnose any pasted error/traceback (and optionally patch the target file)."""
        files = self.extract_candidate_files(error_text, explicit_file=file_path)
        patch = self.diagnose_and_patch("(pasted error)", error_text, files)
        applied = []
        for fix in patch.get("fixes") or []:
            fpath = fix.get("path")
            content = fix.get("content")
            if fpath and isinstance(content, str):
                self._backup_and_write(Path(fpath), content)
                applied.append(fpath)
        patch["patched_files"] = applied
        return patch
