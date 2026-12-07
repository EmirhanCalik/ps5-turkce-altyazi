import { Label, Slider, Switch } from "@heroui/react";
import { useState } from "react";

/** Slider that reports the value once the user lets go (saves one request per drag). */
export function SliderField({
  label,
  value,
  min,
  max,
  step = 1,
  format,
  onChange,
  onCommit,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  format?: (v: number) => string;
  onChange?: (v: number) => void;
  onCommit: (v: number) => void;
}) {
  // Local copy so the thumb follows the pointer even when the parent only
  // updates on commit; re-synced whenever the saved value changes.
  const [current, setCurrent] = useState(value);
  const [synced, setSynced] = useState(value);
  if (value !== synced) {
    setSynced(value);
    setCurrent(value);
  }
  return (
    <Slider
      className="max-w-md"
      value={current}
      minValue={min}
      maxValue={max}
      step={step}
      onChange={(v) => {
        setCurrent(v as number);
        onChange?.(v as number);
      }}
      onChangeEnd={(v) => onCommit(v as number)}
    >
      <Label className="sr-only">{label}</Label>
      <Slider.Output>{({ state }) => (format ? format(state.values[0]) : String(state.values[0]))}</Slider.Output>
      <Slider.Track>
        <Slider.Fill />
        <Slider.Thumb />
      </Slider.Track>
    </Slider>
  );
}

export function Toggle({
  label,
  value,
  onChange,
}: {
  label: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <Switch isSelected={value} onChange={onChange} aria-label={label}>
      <Switch.Content>
        <Switch.Control>
          <Switch.Thumb />
        </Switch.Control>
      </Switch.Content>
    </Switch>
  );
}
