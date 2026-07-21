"use client";

import { useState, KeyboardEvent } from "react";
import "./MoodInput.css";

export interface MoodFormData {
  text: string;
  goal: string;
  intensity: string;
}

export function MoodInput({
  onSubmit,
  isLoading,
}: {
  onSubmit: (form: MoodFormData) => void;
  isLoading?: boolean;
}) {
  const [text, setText] = useState("");

  function submit() {
    if (text.trim() && !isLoading) {
      onSubmit({ text: text.trim(), goal: "match", intensity: "balanced" });
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      submit();
    }
  }

  return (
    <div className="mood-panel glass">
      <label htmlFor="mood">How are you feeling right now?</label>
      <div className="textarea-wrap">
        <textarea
          id="mood"
          placeholder="I've had a long week. I want something warm, funny and easy to disappear into…"
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={1200}
          disabled={isLoading}
        />
        <span className="character-count">{text.length}/1200</span>
      </div>

      <div className="submit-row">
        <span>
          <kbd>Ctrl</kbd> + <kbd>Enter</kbd> to discover
        </span>
        <button className="discover-button" onClick={submit} disabled={!text.trim() || isLoading}>
          {isLoading ? <span className="button-spinner" /> : "Discover my films"}
          <i>→</i>
        </button>
      </div>
    </div>
  );
}

export default MoodInput;
