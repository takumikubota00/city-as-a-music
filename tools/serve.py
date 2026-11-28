#!/usr/bin/env python3
"""
作品を手元で開くための簡易サーバー（キャッシュを使わない）

    python3 tools/serve.py 8000

python3 -m http.server と同じですが、ブラウザに「毎回読み直す」ように伝えます。
ファイルを更新したのに、ブラウザが前の版の音や画像を使い続けるのを防ぐためです。
"""
import sys, os, http.server, socketserver

class NoCache(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()
    def log_message(self, *a):
        pass

if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("", port), NoCache) as s:
        print(f"http://localhost:{port}/ で開いています（Control + C で終了）")
        s.serve_forever()
