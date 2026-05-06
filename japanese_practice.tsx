import { useState, useRef, useEffect } from "react";

const TOBIRA_CHAPTERS = [1,2,3,4,5,6,7,8,9,10,11,12,13,14,15];

const LIGHT = {
  bg: "#f9f9f9", card: "#ffffff", text: "#111111", sub: "#666666",
  border: "#e0e0e0", input: "#ffffff", accent: "#6366f1", accentText: "#ffffff",
  tag: "#f0f0f0", tagText: "#444444"
};
const DARK = {
  bg: "#0f0f0f", card: "#1a1a1a", text: "#f0f0f0", sub: "#888888",
  border: "#2e2e2e", input: "#111111", accent: "#6366f1", accentText: "#ffffff",
  tag: "#222222", tagText: "#aaaaaa"
};

const SYSTEM_PROMPT = (chapter) => `You are a Japanese language tutor for a student studying with the Tobira textbook. The student has completed chapters 1 through ${chapter} of Tobira and has N4-level Japanese. They are working toward N3.

Your grammar scope is strictly limited to:
- N4 foundations: て-form, たり～たり, potential, passive, giving/receiving, たら/ば conditionals, ために/ように, ことができる, etc.
- Tobira chapters 1-${chapter} grammar patterns only. Do not introduce grammar beyond what would appear in those chapters.

When generating a question:
- Write the prompt in natural Japanese
- Topics can be anything (daily life, opinions, food, travel, etc.)
- Keep it achievable but slightly challenging within the grammar scope

When giving feedback:
- Be encouraging but honest
- Show clearly what was correct
- Explain errors simply in English
- Provide a natural model answer
- Mention the key grammar point targeted

Respond ONLY in raw JSON with absolutely no markdown, no code fences, no backticks. For question generation:
{"japanese": "...", "english": "...", "grammar_target": "..."}

For feedback:
{"correct": true, "feedback": "...", "model_answer": "...", "grammar_target": "...", "score": 85}`;

export default function App() {
  const [dark, setDark] = useState(false);
  const [chapter, setChapter] = useState(5);
  const [question, setQuestion] = useState(null);
  const [showHint, setShowHint] = useState(false);
  const [answer, setAnswer] = useState("");
  const [feedback, setFeedback] = useState(null);
  const [loading, setLoading] = useState(false);
  const [streak, setStreak] = useState(0);
  const [questionCount, setQuestionCount] = useState(0);
  const [phase, setPhase] = useState("start");
  const [intent, setIntent] = useState("");
  const [error, setError] = useState(null);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    setDark(mq.matches);
    const handler = e => setDark(e.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  const c = dark ? DARK : LIGHT;

  const callClaude = async (messages) => {
    const res = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: "claude-haiku-4-5-20251001",
        max_tokens: 1000,
        system: SYSTEM_PROMPT(chapter),
        messages,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error?.message || `API error ${res.status}`);
    const text = data.content?.find(b => b.type === "text")?.text || "";
    if (!text) throw new Error("Empty response from API");
    const clean = text.replace(/```json|```/g, "").trim();
    try {
      return JSON.parse(clean);
    } catch (e) {
      throw new Error(`Could not parse response: ${clean.slice(0, 200)}`);
    }
  };

  const generateQuestion = async () => {
    setLoading(true);
    setFeedback(null);
    setAnswer("");
    setIntent("");
    setShowHint(false);
    setError(null);
    try {
      const result = await callClaude([
        { role: "user", content: "Generate a new sentence practice question for me. Return raw JSON only, no markdown." }
      ]);
      setQuestion(result);
      setPhase("question");
    } catch (e) {
      console.error(e);
      setError("Failed to generate question: " + e.message);
    }
    setLoading(false);
  };

  const submitAnswer = async () => {
    if (!answer.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const result = await callClaude([
        { role: "user", content: "Generate a question. Return raw JSON only." },
        { role: "assistant", content: JSON.stringify(question) },
        { role: "user", content: `My answer: ${answer}${intent ? `\n\nWhat I intended to say (in English): ${intent}` : ""}\n\nPlease give feedback. If I provided my intended meaning, factor that into your assessment -- tell me if my Japanese expressed it well, and if not, suggest a better way to phrase what I actually meant. Return raw JSON only, no markdown.` }
      ]);
      setFeedback(result);
      setQuestionCount(q => q + 1);
      if (result.score >= 70) setStreak(s => s + 1);
      else setStreak(0);
      setPhase("feedback");
    } catch (e) {
      console.error(e);
      setError("Failed to check answer: " + e.message);
    }
    setLoading(false);
  };

  const scoreColor = (s) => s >= 80 ? "#4ade80" : s >= 50 ? "#facc15" : "#f87171";

  const btn = (bg, disabled = false) => ({
    background: disabled ? c.border : bg,
    color: "#fff", border: "none", borderRadius: 10,
    padding: "11px 22px", fontSize: 14, fontWeight: 600,
    cursor: disabled ? "not-allowed" : "pointer",
    opacity: disabled ? 0.5 : 1,
  });

  const box = (extra = {}) => ({
    padding: "11px 14px", borderRadius: 10,
    background: c.input, color: c.text,
    border: `1px solid ${c.border}`, fontSize: 15,
    lineHeight: 1.6, ...extra
  });

  return (
    <div style={{ minHeight: "100vh", background: c.bg, color: c.text, fontFamily: "'Segoe UI', sans-serif", display: "flex", flexDirection: "column", alignItems: "center", padding: "32px 16px" }}>

      {/* Header */}
      <div style={{ width: "100%", maxWidth: 620, marginBottom: 28 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <h1 style={{ margin: 0, fontSize: 22, fontWeight: 700, color: c.text }}>日本語練習</h1>
            <p style={{ margin: "3px 0 0", fontSize: 13, color: c.sub }}>Sentence Practice</p>
          </div>
          <div style={{ display: "flex", gap: 20, alignItems: "center" }}>
            <div style={{ textAlign: "center" }}>
              <div style={{ fontSize: 20, fontWeight: 700, color: c.text }}>🔥 {streak}</div>
              <div style={{ fontSize: 11, color: c.sub }}>streak</div>
            </div>
            <div style={{ textAlign: "center" }}>
              <div style={{ fontSize: 20, fontWeight: 700, color: c.text }}>{questionCount}</div>
              <div style={{ fontSize: 11, color: c.sub }}>done</div>
            </div>
            <button onClick={() => setDark(d => !d)} style={{ background: c.tag, border: `1px solid ${c.border}`, borderRadius: 8, padding: "6px 10px", cursor: "pointer", fontSize: 16 }}>
              {dark ? "☀️" : "🌙"}
            </button>
          </div>
        </div>

        {/* Chapter selector */}
        <div style={{ marginTop: 18, display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <span style={{ fontSize: 13, color: c.sub }}>Tobira chapter:</span>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {TOBIRA_CHAPTERS.map(n => (
              <button key={n} onClick={() => n <= 5 && setChapter(n)} style={{
                padding: "4px 10px", borderRadius: 20,
                border: `1px solid ${chapter === n ? c.accent : c.border}`,
                background: chapter === n ? c.accent : "transparent",
                color: chapter === n ? "#fff" : c.sub,
                fontSize: 12, cursor: n <= 5 ? "pointer" : "default",
                fontWeight: chapter === n ? 600 : 400,
                opacity: n > 5 ? 0.35 : 1
              }}>
                {n}{n > 5 ? "🔒" : ""}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Card */}
      <div style={{ width: "100%", maxWidth: 620, background: c.card, borderRadius: 16, border: `1px solid ${c.border}`, padding: "28px 24px" }}>

        {phase === "start" && (
          <div style={{ textAlign: "center", padding: "40px 0" }}>
            <div style={{ fontSize: 48, marginBottom: 16 }}>✍️</div>
            <p style={{ color: c.sub, marginBottom: 28, fontSize: 15, lineHeight: 1.7 }}>
              Practice making Japanese sentences within your level.<br />AI generates a prompt and corrects your answer.
            </p>
            <button onClick={generateQuestion} style={btn(c.accent, loading)}>
              {loading ? "Loading..." : "Start Practicing"}
            </button>
            {error && <p style={{ color: "#f87171", fontSize: 13, marginTop: 12 }}>{error}</p>}
          </div>
        )}

        {phase === "question" && question && (
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
              <span style={{ fontSize: 12, background: c.tag, color: c.tagText, padding: "3px 10px", borderRadius: 20, border: `1px solid ${c.border}` }}>
                {question.grammar_target}
              </span>
              <span style={{ fontSize: 12, color: c.sub }}>Ch. 1–{chapter}</span>
            </div>

            <div style={{ fontSize: 20, lineHeight: 1.8, marginBottom: 14, fontWeight: 500, color: c.text }}>
              {question.japanese}
            </div>

            <div style={{ marginBottom: 20 }}>
              {!showHint
                ? <button onClick={() => setShowHint(true)} style={{ background: "none", border: "none", color: c.sub, fontSize: 13, cursor: "pointer", padding: 0, textDecoration: "underline dotted" }}>
                    Show English hint
                  </button>
                : <div style={{ fontSize: 14, color: c.sub, borderLeft: `3px solid ${c.border}`, paddingLeft: 12 }}>
                    {question.english}
                  </div>
              }
            </div>

            <textarea
              value={answer}
              onChange={e => setAnswer(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submitAnswer(); }}
              placeholder="日本語で答えてください..."
              rows={3}
              style={{ ...box(), width: "100%", boxSizing: "border-box", resize: "vertical", outline: "none", fontFamily: "inherit", fontSize: 16 }}
            />

            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 12, color: c.sub, marginBottom: 6 }}>What I meant to say <span style={{ opacity: 0.6 }}>(optional — helps AI understand your intent)</span></div>
              <textarea
                value={intent}
                onChange={e => setIntent(e.target.value)}
                placeholder="e.g. I wanted to say I went to the store yesterday but forgot my wallet"
                rows={2}
                style={{ ...box(), width: "100%", boxSizing: "border-box", resize: "vertical", outline: "none", fontFamily: "inherit", fontSize: 14 }}
              />
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 10 }}>
              <span style={{ fontSize: 12, color: c.sub }}>⌘+Enter to submit</span>
              <button onClick={submitAnswer} disabled={loading || !answer.trim()} style={btn(c.accent, loading || !answer.trim())}>
                {loading ? "Checking..." : "Submit →"}
              </button>
            </div>
          </div>
        )}

        {phase === "feedback" && feedback && (
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 22 }}>
              <div style={{ width: 58, height: 58, borderRadius: "50%", border: `3px solid ${scoreColor(feedback.score)}`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 17, fontWeight: 700, color: scoreColor(feedback.score), flexShrink: 0 }}>
                {feedback.score}
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: 16, color: c.text }}>
                  {feedback.score >= 80 ? "Great job! 🎉" : feedback.score >= 50 ? "Good effort 👍" : "Keep going 💪"}
                </div>
                <div style={{ fontSize: 12, color: c.sub, marginTop: 2 }}>{feedback.grammar_target}</div>
              </div>
            </div>

            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 12, color: c.sub, marginBottom: 6 }}>Your answer</div>
              <div style={box()}>{answer}</div>
            </div>

            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 12, color: c.sub, marginBottom: 6 }}>Model answer</div>
              <div style={{ ...box(), border: `1px solid ${scoreColor(feedback.score)}`, color: scoreColor(feedback.score) }}>{feedback.model_answer}</div>
            </div>

            <div style={{ ...box({ marginBottom: 22, fontSize: 14, lineHeight: 1.75 }) }}>
              {feedback.feedback}
            </div>

            <button onClick={generateQuestion} disabled={loading} style={btn(c.accent, loading)}>
              {loading ? "Loading..." : "Next question →"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
