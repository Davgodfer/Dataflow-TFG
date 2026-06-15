import React, { useState } from "react";
import { Routes, Route, Link, Navigate } from "react-router-dom";
import {
  AppBar,
  Toolbar,
  Typography,
  Container,
  Button,
  Box,
  Paper,
  Stack,
} from "@mui/material";
import UploadFileIcon    from "@mui/icons-material/UploadFile";
import HistoryIcon       from "@mui/icons-material/History";
import StorageIcon       from "@mui/icons-material/Storage";
import DashboardIcon     from "@mui/icons-material/Dashboard";
import InsightsIcon      from "@mui/icons-material/Insights";
import LogoutIcon        from "@mui/icons-material/Logout";
import AccountCircleIcon from "@mui/icons-material/AccountCircle";
import Sidebar, { APP_BAR_HEIGHT } from "./components/Sidebar";
import DynamicMapper        from "./components/DynamicMapper";
import ImportHistory        from "./components/ImportHistory";
import DataViewer           from "./components/DataViewer";
import Dashboard            from "./components/Dashboard";
import AnalyticsDashboard   from "./components/AnalyticsDashboard";
import Login                from "./components/Login";

function Welcome() {
  return (
    <Paper
      sx={{
        p: { xs: 4, md: 6 },
        mt: 4,
        textAlign: "center",
        position: "relative",
        overflow: "hidden",
        background:
          "radial-gradient(ellipse at 50% -20%, rgba(6,182,212,0.10) 0%, rgba(255,255,255,0) 60%), #ffffff",
        border: "1px solid",
        borderColor: "divider",
      }}
    >
      <Box
        sx={{
          display: "inline-flex",
          mb: 2,
          p: 1.5,
          borderRadius: "50%",
          background: "linear-gradient(135deg, #0d9488 0%, #06b6d4 100%)",
          boxShadow: "0 8px 20px rgba(13,148,136,0.30)",
        }}
      >
        <InsightsIcon sx={{ color: "white", fontSize: 34 }} />
      </Box>
      <Typography
        variant="h4"
        gutterBottom
        sx={{
          fontWeight: 800,
          background: "linear-gradient(135deg, #0d9488 0%, #06b6d4 100%)",
          WebkitBackgroundClip: "text",
          WebkitTextFillColor: "transparent",
          backgroundClip: "text",
        }}
      >
        DataFlow
      </Typography>
      <Typography variant="body1" color="text.secondary" sx={{ mb: 3, maxWidth: 560, mx: "auto" }}>
        Sube ficheros, mapea columnas y valida los datos antes de importarlos.
      </Typography>
      <Stack direction="row" spacing={2} justifyContent="center" flexWrap="wrap">
        <Button
          variant="contained"
          startIcon={<UploadFileIcon />}
          component={Link}
          to="/importacion/universal"
        >
          Nueva importación
        </Button>
        <Button
          variant="outlined"
          startIcon={<DashboardIcon />}
          component={Link}
          to="/dashboard"
        >
          Dashboard
        </Button>
        <Button
          variant="outlined"
          startIcon={<InsightsIcon />}
          component={Link}
          to="/analytics"
        >
          Analytics
        </Button>
        <Button
          variant="outlined"
          startIcon={<StorageIcon />}
          component={Link}
          to="/datos"
        >
          Datos
        </Button>
        <Button
          variant="outlined"
          startIcon={<HistoryIcon />}
          component={Link}
          to="/importacion/historial"
        >
          Historial
        </Button>
      </Stack>
    </Paper>
  );
}

/* Protects routes — redirects to /login if no token */
function PrivateRoute({ children }) {
  return localStorage.getItem("access_token") ? children : <Navigate to="/login" replace />;
}

export default function App() {
  const [user, setUser] = useState(
    localStorage.getItem("access_token") ? localStorage.getItem("username") ?? "Usuario" : null
  );
  const [sidebarOpen, setSidebarOpen] = useState(true);

  function handleLogin(username) {
    localStorage.setItem("username", username);
    setUser(username);
  }

  function handleLogout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("username");
    setUser(null);
  }

  return (
    <Box sx={{ display: "flex", flexDirection: "column", minHeight: "100vh" }}>

      {/* ── AppBar minimalista: título + usuario/logout ────────────────── */}
      <AppBar
        position="sticky"
        sx={{
          top: 0,
          zIndex: (t) => t.zIndex.drawer + 1,
          background: "linear-gradient(135deg, rgba(13,148,136,0.92) 0%, rgba(6,182,212,0.92) 100%)",
          backdropFilter: "blur(10px)",
          WebkitBackdropFilter: "blur(10px)",
          boxShadow: "0 1px 0 rgba(255,255,255,0.10), 0 4px 18px rgba(13,148,136,0.28)",
        }}
      >
        <Toolbar sx={{ minHeight: `${APP_BAR_HEIGHT}px !important` }}>
          <Box
            component={Link}
            to="/dashboard"
            sx={{ display: "flex", alignItems: "center", gap: 1, flexGrow: 1, textDecoration: "none", color: "inherit" }}
          >
            <InsightsIcon sx={{ fontSize: 22 }} />
            <Typography variant="h6" sx={{ fontWeight: 700, letterSpacing: "-0.3px" }}>
              DataFlow
            </Typography>
          </Box>

          {user ? (
            <Button
              color="inherit"
              startIcon={<LogoutIcon />}
              onClick={handleLogout}
            >
              {user}
            </Button>
          ) : (
            <Button color="inherit" startIcon={<AccountCircleIcon />} component={Link} to="/login">
              Iniciar sesión
            </Button>
          )}
        </Toolbar>
      </AppBar>

      {/* ── Sidebar + contenido ───────────────────────────────────────── */}
      <Box sx={{ display: "flex", flex: 1 }}>
        {user && (
          <Sidebar
            open={sidebarOpen}
            onToggle={() => setSidebarOpen((p) => !p)}
            user={user}
            onLogout={handleLogout}
          />
        )}

        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Container maxWidth="xl" sx={{ py: 3 }}>
            <Routes>
              <Route path="/login" element={
                user ? <Navigate to="/" replace /> : <Login onLogin={handleLogin} />
              } />
              <Route path="/" element={
                <PrivateRoute><Welcome /></PrivateRoute>
              } />
              <Route path="/importacion/universal" element={
                <PrivateRoute><DynamicMapper /></PrivateRoute>
              } />
              <Route path="/importacion/historial" element={
                <PrivateRoute><ImportHistory /></PrivateRoute>
              } />
              <Route path="/datos" element={
                <PrivateRoute><DataViewer /></PrivateRoute>
              } />
              <Route path="/dashboard" element={
                <PrivateRoute><Dashboard /></PrivateRoute>
              } />
              <Route path="/analytics" element={
                <PrivateRoute><AnalyticsDashboard /></PrivateRoute>
              } />
            </Routes>
          </Container>
        </Box>
      </Box>
    </Box>
  );
}
