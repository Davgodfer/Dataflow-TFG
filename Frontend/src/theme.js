import { createTheme } from "@mui/material/styles";

const softShadows = [
  "none",
  "0 1px 2px rgba(0,0,0,0.04)",
  "0 1px 3px rgba(0,0,0,0.05), 0 1px 2px rgba(0,0,0,0.03)",
  "0 4px 6px -1px rgba(0,0,0,0.05), 0 2px 4px -1px rgba(0,0,0,0.03)",
  "0 5px 8px -1px rgba(0,0,0,0.06), 0 3px 5px -1px rgba(0,0,0,0.04)",
  "0 6px 10px -2px rgba(0,0,0,0.06), 0 4px 6px -2px rgba(0,0,0,0.04)",
  "0 8px 12px -2px rgba(0,0,0,0.07), 0 4px 8px -2px rgba(0,0,0,0.04)",
  "0 10px 14px -3px rgba(0,0,0,0.07), 0 5px 8px -2px rgba(0,0,0,0.04)",
  "0 10px 15px -3px rgba(0,0,0,0.07), 0 5px 10px -2px rgba(0,0,0,0.04)",
  "0 12px 18px -3px rgba(0,0,0,0.07), 0 6px 10px -3px rgba(0,0,0,0.04)",
  "0 14px 20px -4px rgba(0,0,0,0.08), 0 6px 12px -3px rgba(0,0,0,0.05)",
  "0 16px 24px -4px rgba(0,0,0,0.08), 0 8px 14px -3px rgba(0,0,0,0.05)",
  "0 18px 28px -5px rgba(0,0,0,0.08), 0 8px 16px -4px rgba(0,0,0,0.05)",
  "0 20px 30px -5px rgba(0,0,0,0.09), 0 10px 18px -4px rgba(0,0,0,0.05)",
  "0 22px 32px -6px rgba(0,0,0,0.09), 0 10px 20px -5px rgba(0,0,0,0.05)",
  "0 24px 36px -6px rgba(0,0,0,0.09), 0 12px 22px -5px rgba(0,0,0,0.05)",
  "0 26px 40px -6px rgba(0,0,0,0.10), 0 12px 24px -6px rgba(0,0,0,0.06)",
  "0 28px 44px -7px rgba(0,0,0,0.10), 0 14px 26px -6px rgba(0,0,0,0.06)",
  "0 30px 48px -7px rgba(0,0,0,0.10), 0 14px 28px -7px rgba(0,0,0,0.06)",
  "0 32px 52px -8px rgba(0,0,0,0.11), 0 16px 30px -7px rgba(0,0,0,0.06)",
  "0 34px 56px -8px rgba(0,0,0,0.11), 0 16px 32px -8px rgba(0,0,0,0.07)",
  "0 36px 60px -9px rgba(0,0,0,0.12), 0 18px 34px -8px rgba(0,0,0,0.07)",
  "0 38px 64px -9px rgba(0,0,0,0.12), 0 18px 36px -9px rgba(0,0,0,0.07)",
  "0 40px 68px -10px rgba(0,0,0,0.13), 0 20px 38px -9px rgba(0,0,0,0.07)",
  "0 20px 25px -5px rgba(0,0,0,0.10), 0 10px 10px -5px rgba(0,0,0,0.04)",
];

// ── Paleta Teal → Cian ───────────────────────────────────────────────
const palette = {
  primary: {
    main: "#0d9488",     // teal 600
    light: "#14b8a6",    // teal 500
    dark: "#0f766e",     // teal 700
    contrastText: "#ffffff",
  },
  secondary: {
    main: "#06b6d4",     // cyan 500
    light: "#22d3ee",    // cyan 400
    dark: "#0891b2",     // cyan 600
    contrastText: "#ffffff",
  },
  success: { main: "#16a34a", light: "#22c55e", dark: "#15803d" },
  warning: { main: "#f59e0b", light: "#fbbf24", dark: "#d97706" },
  error:   { main: "#e11d48", light: "#f43f5e", dark: "#be123c" },
  info:    { main: "#06b6d4", light: "#22d3ee", dark: "#0891b2" },
  background: {
    default: "#f4f7f9",
    paper: "#ffffff",
  },
  text: {
    primary: "#0f172a",   // slate 900
    secondary: "#64748b", // slate 500
  },
  divider: "rgba(15, 23, 42, 0.08)",
};

// Degradado de marca, reutilizable en AppBar / botones / acentos
const BRAND_GRADIENT = "linear-gradient(135deg, #0d9488 0%, #06b6d4 100%)";
const BRAND_GRADIENT_HOVER = "linear-gradient(135deg, #0f766e 0%, #0891b2 100%)";

const theme = createTheme({
  palette,
  shape: { borderRadius: 10 },
  typography: {
    fontFamily: '"Roboto","Helvetica","Arial",sans-serif',
    h4: { fontWeight: 700, letterSpacing: "-0.5px" },
    h5: { fontWeight: 700, letterSpacing: "-0.3px" },
    h6: { fontWeight: 600 },
    subtitle1: { fontWeight: 600 },
    button: { fontWeight: 600, textTransform: "none" },
  },
  shadows: softShadows,

  components: {
    // ── Mesh Gradient en body (tonos teal) ─────────────────────────
    MuiCssBaseline: {
      styleOverrides: {
        body: {
          background:
            "radial-gradient(ellipse at 20% 0%, #ecfeff 0%, #f8fafc 45%, #f4f7f9 100%)",
          minHeight: "100vh",
        },
      },
    },

    // ── Paper: transición suave ────────────────────────────────────
    MuiPaper: {
      styleOverrides: {
        root: {
          backgroundImage: "none",
          transition:
            "box-shadow 0.2s ease-in-out, transform 0.2s ease-in-out",
        },
      },
    },

    // ── stickyHeader glassmorphism ─────────────────────────────────
    MuiTableCell: {
      styleOverrides: {
        stickyHeader: {
          backgroundColor: "rgba(255, 255, 255, 0.82)",
          backdropFilter: "blur(8px)",
          WebkitBackdropFilter: "blur(8px)",
        },
      },
    },

    // ── Botones: fade suave + gradiente de marca en contained ──────
    MuiButton: {
      styleOverrides: {
        root: {
          transition: "all 0.2s ease-in-out",
        },
        containedPrimary: {
          background: BRAND_GRADIENT,
          boxShadow: "0 4px 12px rgba(13,148,136,0.25)",
          "&:hover": {
            background: BRAND_GRADIENT_HOVER,
            boxShadow: "0 6px 18px rgba(13,148,136,0.35)",
          },
          // Estado deshabilitado: gris apagado y sin sombra de color
          // (el gradiente de marca pisaba el disabled por defecto de MUI).
          "&.Mui-disabled": {
            background: "rgba(15, 23, 42, 0.10)",
            color: "rgba(15, 23, 42, 0.30)",
            boxShadow: "none",
          },
        },
      },
    },

    // ── Chips: bordes redondeados coherentes ───────────────────────
    MuiChip: {
      styleOverrides: {
        root: { fontWeight: 500 },
      },
    },

    // ── Filas de tabla: hover fade ─────────────────────────────────
    MuiTableRow: {
      styleOverrides: {
        root: {
          transition: "background-color 0.2s ease-in-out",
        },
      },
    },

    // ── ListItemButton: hover fade ─────────────────────────────────
    MuiListItemButton: {
      styleOverrides: {
        root: {
          transition:
            "background-color 0.2s ease-in-out, color 0.2s ease-in-out, box-shadow 0.2s ease-in-out",
        },
      },
    },

    // ── IconButton: hover suave ────────────────────────────────────
    MuiIconButton: {
      styleOverrides: {
        root: {
          transition:
            "background-color 0.2s ease-in-out, color 0.2s ease-in-out",
        },
      },
    },
  },
});

export { BRAND_GRADIENT, BRAND_GRADIENT_HOVER };
export default theme;
