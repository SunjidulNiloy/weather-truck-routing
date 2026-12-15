import { useEffect, useId, useRef, useState } from "react";
import { api } from "../api";
import type { Place, PlaceInputValue } from "../types";

interface Props {
  label: string;
  value: PlaceInputValue;
  onChange: (v: PlaceInputValue) => void;
  placeholder?: string;
  invalid?: boolean;
}

/** Text input with debounced place suggestions and keyboard navigation. */
export default function PlaceInput({ label, value, onChange, placeholder, invalid }: Props) {
  const id = useId();
  const [options, setOptions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const typed = useRef(false);

  useEffect(() => {
    const q = value.label.trim();
    if (!typed.current || q.length < 2 || value.lat != null) {
      setOptions([]);
      return;
    }
    const ctrl = new AbortController();
    const t = window.setTimeout(() => {
      api
        .geocode(q, ctrl.signal)
        .then((r) => {
          setOptions(r);
          setActive(-1);
          setOpen(true);
        })
        .catch(() => setOptions([]));
    }, 250);
    return () => {
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [value.label, value.lat]);

  const pick = (p: Place) => {
    typed.current = false;
    onChange({ label: p.label, lat: p.lat, lon: p.lon, tz: p.tz });
    setOpen(false);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || options.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (a + 1) % options.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (a <= 0 ? options.length - 1 : a - 1));
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      pick(options[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const listId = `${id}-list`;
  return (
    <div className="field place-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        autoComplete="off"
        role="combobox"
        aria-expanded={open && options.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-invalid={invalid || undefined}
        placeholder={placeholder}
        value={value.label}
        onChange={(e) => {
          typed.current = true;
          onChange({ label: e.target.value });
        }}
        onFocus={() => options.length && setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onKeyDown={onKeyDown}
      />
      {value.lat != null && (
        <span className="pin-ok" title="Location picked">
          ●
        </span>
      )}
      {open && options.length > 0 && (
        <ul id={listId} role="listbox" className="suggestions">
          {options.map((p, i) => (
            <li
              key={`${p.lat},${p.lon},${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : undefined}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(p);
              }}
            >
              {p.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
