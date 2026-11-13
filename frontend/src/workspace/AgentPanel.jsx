import { useRef, useState } from "react";

const INITIAL_MESSAGE = {
  role: "agent",
  text: "Agent panel is online. I'm not wired to a live model yet — once a provider is connected I'll respond here with real analysis.",
};

function AgentPanel() {
  const [messages, setMessages] = useState([INITIAL_MESSAGE]);
  const [draft, setDraft] = useState("");
  const listRef = useRef(null);

  const scrollToBottom = () => {
    requestAnimationFrame(() => {
      if (listRef.current) {
        listRef.current.scrollTop = listRef.current.scrollHeight;
      }
    });
  };

  const handleSend = (e) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;

    setMessages((prev) => [...prev, { role: "user", text }]);
    setDraft("");
    scrollToBottom();

    setTimeout(() => {
      setMessages((prev) => [
        ...prev,
        { role: "agent", text: "Got it — logged for when live analysis is connected." },
      ]);
      scrollToBottom();
    }, 500);
  };

  return (
    <aside className="agent-panel">
      <div className="agent-panel-header">Agent</div>

      <div className="agent-messages" ref={listRef}>
        {messages.map((m, i) => (
          <div key={i} className={`agent-message agent-message-${m.role}`}>
            {m.text}
          </div>
        ))}
      </div>

      <form className="agent-input-row" onSubmit={handleSend}>
        <input
          className="input agent-input"
          type="text"
          placeholder="Ask the agent…"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <button className="agent-send-button" type="submit">Send</button>
      </form>
    </aside>
  );
}

export default AgentPanel;
