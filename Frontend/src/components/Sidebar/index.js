import React from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Box,
  Drawer,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  IconButton,
  Typography,
  Tooltip,
  Divider,
} from "@mui/material";
import MenuIcon          from "@mui/icons-material/Menu";
import ChevronLeftIcon   from "@mui/icons-material/ChevronLeft";
import UploadFileIcon    from "@mui/icons-material/UploadFile";
import DashboardIcon     from "@mui/icons-material/Dashboard";
import InsightsIcon      from "@mui/icons-material/Insights";
import StorageIcon       from "@mui/icons-material/Storage";
import HistoryIcon       from "@mui/icons-material/History";
import LogoutIcon        from "@mui/icons-material/Logout";
import AccountCircleIcon from "@mui/icons-material/AccountCircle";

export const DRAWER_EXPANDED  = 240;
export const DRAWER_COLLAPSED = 64;
export const APP_BAR_HEIGHT   = 48;

const MENU_ITEMS = [
  { id: "importar",  icon: <UploadFileIcon />, label: "Importar",   path: "/importacion/universal" },
  { id: "dashboard", icon: <DashboardIcon />,  label: "Dashboard",  path: "/dashboard" },
  { id: "analytics", icon: <InsightsIcon />,   label: "Analytics",  path: "/analytics" },
  { id: "datos",     icon: <StorageIcon />,    label: "Datos",  path: "/datos" },
  { id: "historial", icon: <HistoryIcon />,    label: "Historial",  path: "/importacion/historial" },
];

export default function Sidebar({ open, onToggle, user, onLogout }) {
  const location = useLocation();
  const navigate = useNavigate();

  return (
    <Drawer
      variant="permanent"
      sx={{
        width: open ? DRAWER_EXPANDED : DRAWER_COLLAPSED,
        flexShrink: 0,
        transition: "width 0.3s ease",
        "& .MuiDrawer-paper": {
          width: open ? DRAWER_EXPANDED : DRAWER_COLLAPSED,
          transition: "width 0.3s ease",
          overflowX: "hidden",
          boxSizing: "border-box",
          display: "flex",
          flexDirection: "column",
          top: APP_BAR_HEIGHT,
          height: `calc(100vh - ${APP_BAR_HEIGHT}px)`,
        },
      }}
    >
      {/* ── Header: toggle + título ──────────────────────────────────── */}
      <Box
        sx={{
          display: "flex",
          alignItems: "center",
          px: 1,
          py: 1,
          minHeight: 56,
          flexShrink: 0,
        }}
      >
        <IconButton onClick={onToggle} size="small" sx={{ flexShrink: 0 }}>
          {open ? <ChevronLeftIcon /> : <MenuIcon />}
        </IconButton>
        {open && (
          <Typography variant="subtitle2" fontWeight="bold" noWrap sx={{ ml: 1.5 }}>
            DataFlow
          </Typography>
        )}
      </Box>

      <Divider />

      {/* ── Ítems de navegación ──────────────────────────────────────── */}
      <List sx={{ flex: 1, py: 1 }}>
        {MENU_ITEMS.map(({ id, icon, label, path }) => {
          const active = location.pathname === path;
          return (
            <Tooltip key={id} title={open ? "" : label} placement="right" arrow>
              <ListItemButton
                onClick={() => navigate(path)}
                selected={active}
                sx={{
                  borderRadius: 1.5,
                  mx: 0.75,
                  mb: 0.5,
                  minHeight: 44,
                  px: open ? 2 : 0,
                  justifyContent: open ? "flex-start" : "center",
                  ...(active && {
                    bgcolor: "primary.main",
                    color: "primary.contrastText",
                    "&.Mui-selected": { bgcolor: "primary.main" },
                    "&.Mui-selected:hover": { bgcolor: "primary.dark" },
                    "& .MuiListItemIcon-root": { color: "primary.contrastText" },
                  }),
                }}
              >
                <ListItemIcon
                  sx={{
                    minWidth: 0,
                    mr: open ? 2 : "auto",
                    justifyContent: "center",
                    color: active ? "inherit" : "text.secondary",
                  }}
                >
                  {icon}
                </ListItemIcon>
                {open && (
                  <ListItemText
                    primary={label}
                    primaryTypographyProps={{
                      variant: "body2",
                      fontWeight: active ? 600 : 400,
                    }}
                  />
                )}
              </ListItemButton>
            </Tooltip>
          );
        })}
      </List>

      <Divider />

      {/* ── Usuario / cerrar sesión ──────────────────────────────────── */}
      <Box sx={{ py: 1, flexShrink: 0 }}>
        {open ? (
          <ListItemButton
            onClick={onLogout}
            sx={{ borderRadius: 1.5, mx: 0.75, minHeight: 44, px: 2 }}
          >
            <ListItemIcon sx={{ minWidth: 0, mr: 2, justifyContent: "center", color: "text.secondary" }}>
              <LogoutIcon fontSize="small" />
            </ListItemIcon>
            <Box sx={{ minWidth: 0 }}>
              <Typography variant="body2" fontWeight={500} noWrap>
                {user}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Cerrar sesión
              </Typography>
            </Box>
          </ListItemButton>
        ) : (
          <Tooltip title={`${user} · Cerrar sesión`} placement="right" arrow>
            <Box sx={{ display: "flex", justifyContent: "center", py: 0.5 }}>
              <IconButton onClick={onLogout} size="small">
                <AccountCircleIcon fontSize="small" />
              </IconButton>
            </Box>
          </Tooltip>
        )}
      </Box>
    </Drawer>
  );
}
