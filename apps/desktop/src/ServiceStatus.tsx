import { invoke } from "@tauri-apps/api/core";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";

export default function ServiceStatus() {
  const [attempt, setAttempt] = useState(0);
  const [message, setMessage] = useState("Connecting to local service…");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    setFailed(false);
    setMessage("Connecting to local service…");
    async function check() {
      try {
        const health = await invoke<{ status: string; version: string }>("backend_health");
        if (!active) return;
        if (health.status !== "ready") throw new Error();
        setMessage(`Local service ready · v${health.version}`);
        timer = setTimeout(check, 15000);
      } catch (error) {
        if (!active) return;
        setFailed(true);
        setMessage(typeof error === "string" ? error : "Cannot reach the local service.");
      }
    }
    void check();
    return () => { active = false; clearTimeout(timer); };
  }, [attempt]);

  return <div className="service-status">
    <span role="status">{message}</span>
    {failed && <Button variant="outline" size="sm" onClick={() => setAttempt(attempt + 1)}>Retry</Button>}
  </div>;
}
