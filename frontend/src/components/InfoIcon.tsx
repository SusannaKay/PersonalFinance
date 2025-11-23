import React, { useState } from "react";

type InfoIconProps = {
  label: string;
};

const InfoIcon: React.FC<InfoIconProps> = ({ label }) => {
  const [open, setOpen] = useState(false);
  return (
    <span className="info-wrapper">
      <button
        type="button"
        className="info-icon"
        aria-label={label}
        onClick={() => setOpen((prev) => !prev)}
        onBlur={() => setOpen(false)}
      >
        i
      </button>
      <span className={`info-tooltip${open ? " visible" : ""}`}>{label}</span>
    </span>
  );
};

export default InfoIcon;
