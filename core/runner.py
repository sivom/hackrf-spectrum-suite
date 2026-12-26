import subprocess
import threading

class HackRFRunner:
    def __init__(self, log_callback):
        self.log = log_callback
        self.active_proc = None

    def run_async(self, cmd, on_complete=None):
        def worker():
            self.log(f"\n[EXEC] {' '.join(cmd)}\n" + "-" * 55)
            try:
                self.active_proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                for line in self.active_proc.stdout:
                    self.log(line.rstrip())
                self.active_proc.wait()
            except FileNotFoundError:
                self.log(f"[ERROR] Executable not found: {cmd[0]}")
            except Exception as e:
                self.log(f"[ERROR] {e}")
            finally:
                self.active_proc = None
                if on_complete:
                    on_complete()

        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        if self.active_proc and self.active_proc.poll() is None:
            self.active_proc.terminate()
            self.log("[STOPPED] Process terminated by user.")
