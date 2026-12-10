"use client";

import { useState } from "react";

interface PasswordInputProps {
  label: string;
  name: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete?: string;
  minLength?: number;
  maxLength?: number;
  required?: boolean;
  toggleLabel?: string;
}

export function PasswordInput({
  label,
  name,
  value,
  onChange,
  autoComplete = "current-password",
  minLength,
  maxLength,
  required = true,
  toggleLabel = "password",
}: PasswordInputProps) {
  const [visible, setVisible] = useState(false);

  return (
    <>
      <label>
        {label}
        <input
          name={name}
          type={visible ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete={autoComplete}
          minLength={minLength}
          maxLength={maxLength}
          required={required}
        />
      </label>
      <button
        type="button"
        className="quiet password-toggle"
        onClick={() => setVisible((prev) => !prev)}
      >
        {visible ? `Hide ${toggleLabel}` : `Show ${toggleLabel}`}
      </button>
    </>
  );
}
