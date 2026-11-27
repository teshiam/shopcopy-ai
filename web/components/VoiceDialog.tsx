"use client";

import { useState } from "react";
import type { BrandVoice } from "@/lib/api";

type Props = {
  voice: BrandVoice;
  freeMode: boolean;
  onSave: (voice: BrandVoice) => Promise<void>;
  onClose: () => void;
};

export default function VoiceDialog({ voice, freeMode, onSave, onClose }: Props) {
  const [draft, setDraft] = useState({ ...voice, banned: voice.banned_words.join(", ") });
  const [saving, setSaving] = useState(false);

  async function submit() {
    setSaving(true);
    const { banned, ...rest } = draft;
    await onSave({
      ...rest,
      banned_words: banned.split(",").map((w) => w.trim()).filter(Boolean),
    });
    setSaving(false);
    onClose();
  }

  const set = (key: keyof typeof draft) => (value: string) => setDraft({ ...draft, [key]: value });

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label="Brand voice" onClick={onClose}>
      <div className="dialog" onClick={(e) => e.stopPropagation()}>
        <h2>Brand voice</h2>
        <p className="muted">
          Applied to every generation. Banned words are always checked, in every mode.
          {freeMode && " Tone and audience need a connected LLM; free template mode ignores them."}
        </p>
        <label>
          Tone
          <textarea rows={2} value={draft.tone} onChange={(e) => set("tone")(e.target.value)} />
        </label>
        <label>
          Audience
          <input value={draft.audience} onChange={(e) => set("audience")(e.target.value)} />
        </label>
        <label>
          Banned words (comma-separated)
          <input value={draft.banned} onChange={(e) => set("banned")(e.target.value)} />
        </label>
        <label>
          Extra notes
          <textarea rows={2} value={draft.notes} onChange={(e) => set("notes")(e.target.value)} />
        </label>
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" onClick={submit} disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      </div>
    </div>
  );
}
