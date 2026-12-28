"""End-to-end test against fake AnkiConnect and Azure servers. Never touches Anki."""
import base64, json, os, subprocess, sys, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_POST(self):
        s, raw = self.server, self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/tts":
            s.ssml.append(raw.decode())
            self.send_response(200); self.end_headers(); self.wfile.write(b"mp3"); return
        q = json.loads(raw); a, p = q["action"], q["params"]
        result = None
        if a == "modelFieldNames": result = s.fields
        elif a == "modelFieldAdd": s.fields.append(p["fieldName"])
        elif a == "modelTemplates": result = s.templates
        elif a == "updateModelTemplates": s.templates.update(p["model"]["templates"])
        elif a == "findNotes": result = list(s.notes)
        elif a == "notesInfo":
            result = [{"noteId": i, "fields": {f: {"value": s.notes[i].get(f, "")} for f in s.fields}}
                      for i in p["notes"]]
        elif a == "storeMediaFile": s.media[p["filename"]] = base64.b64decode(p["data"]); result = p["filename"]
        elif a == "updateNoteFields": s.notes[p["note"]["id"]].update(p["note"]["fields"])
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps({"result": result, "error": None}).encode())


class EndToEnd(unittest.TestCase):
    def setUp(self):
        s = self.s = HTTPServer(("127.0.0.1", 0), Fake)
        s.fields = ["Expression", "Expression-ReadingsOnly", "Context1"]
        s.templates = {"JE": {"Front": "f", "Back": "<b>{{furigana:Expression-ReadingsInline}}</span> x"}}
        s.notes = {1: {"Expression": "Expression", "Context1": "Context1"},
                   2: {"Expression": "昨夜", "Expression-ReadingsOnly": "さくや", "Context1": "<b>昨夜</b>は&amp;"},
                   3: {"Expression": "服", "Expression-ReadingsOnly": "ふく"}}
        s.media, s.ssml = {}, []
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close); self.addCleanup(s.shutdown)

    def run_it(self, *args):
        url = f"http://127.0.0.1:{self.s.server_port}"
        env = {**os.environ, "ANKICONNECT_URL": url, "AZURE_SPEECH_ENDPOINT": url + "/tts",
               "AZURE_SPEECH_KEY": "fake", "AZURE_SPEECH_REGION": "test"}
        subprocess.run([sys.executable, os.path.join(HERE, "satori_audio.py"), *args],
                       env=env, check=True, capture_output=True)

    def test_flow(self):
        s = self.s
        self.run_it("setup"); self.run_it("setup")
        self.assertEqual(s.fields[-2:], ["ExpressionAudio", "Context1Audio"])
        self.assertEqual(s.templates["JE"]["Front"], "f")
        for tag in ("{{ExpressionAudio}}", "{{Context1Audio}}"):
            self.assertEqual(s.templates["JE"]["Back"].count(tag), 1)
        self.run_it("add", "--dry-run"); self.assertEqual(s.ssml, [])
        self.run_it("add", "--limit", "1", "--delay", "0"); self.assertEqual(len(s.ssml), 2)
        self.assertIn(">昨夜は&amp;<", s.ssml[1])
        self.run_it("add", "--delay", "0"); self.assertEqual(len(s.ssml), 3)
        self.run_it("add", "--delay", "0"); self.assertEqual(len(s.ssml), 3)
        self.assertNotIn("ExpressionAudio", s.notes[1])
        before = s.notes[2]["ExpressionAudio"]
        self.run_it("add", "--redo", "昨夜", "--kana", "--delay", "0")
        self.assertEqual(len(s.ssml), 4); self.assertIn(">さくや<", s.ssml[3])
        self.assertNotEqual(s.notes[2]["ExpressionAudio"], before)
        self.assertEqual(len(s.media), 4)


if __name__ == "__main__":
    unittest.main()
