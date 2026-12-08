export const THEME_GROUPS = [
  {
    label: "Classic",
    themes: [
      { id: "dark", name: "Midnight", swatchBg: "#0B0D12", swatchAccent: "#42C7DB" },
      { id: "light", name: "Light", swatchBg: "#F4F5F8", swatchAccent: "#0B7F92" },
    ],
  },
  {
    label: "Retro terminals",
    themes: [
      { id: "sunset-arcade", name: "Sunset Arcade", swatchBg: "#171126", swatchAccent: "#FF4FA3" },
      { id: "cold-industrial", name: "Cold Industrial", swatchBg: "#08101A", swatchAccent: "#4FD1C5" },
      { id: "matrix-terminal", name: "Matrix Terminal", swatchBg: "#020804", swatchAccent: "#00FF66" },
      { id: "retro-home", name: "Retro Home Computer", swatchBg: "#0A1128", swatchAccent: "#FBBF24" },
    ],
  },
  {
    label: "Modern",
    themes: [
      { id: "arctic-glass", name: "Arctic Glass", swatchBg: "#F4FAFC", swatchAccent: "#2176AE" },
    ],
  },
  {
    label: "Engineering",
    themes: [
      { id: "blueprint", name: "Blueprint Drafting Board", swatchBg: "#10243A", swatchAccent: "#5DADE2" },
      { id: "field-notebook", name: "Engineer's Field Notebook", swatchBg: "#F2EBDD", swatchAccent: "#287271" },
    ],
  },
];

export const THEMES = THEME_GROUPS.flatMap((group) => group.themes);
export const THEME_IDS = new Set(THEMES.map((theme) => theme.id));
