import React, { useState, useMemo, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom';
import { createTheme, ThemeProvider, CssBaseline, AppBar, Toolbar, Typography, Box, IconButton, Menu, MenuItem, CircularProgress } from '@mui/material';
import MenuIcon from '@mui/icons-material/Menu';
import Brightness4Icon from '@mui/icons-material/Brightness4'; // Moon icon
import Brightness7Icon from '@mui/icons-material/Brightness7'; // Sun icon
import ChatBubbleOutlineIcon from '@mui/icons-material/ChatBubbleOutline';
import Login from './components/Login';
import Register from './components/Register';
import Dashboard from './components/Dashboard';
import AdminPanel from './components/AdminPanel';
import ChangePassword from './components/ChangePassword'; // Import ChangePassword component
import { AuthProvider, useAuth } from './context/AuthContext';
import './App.css';
import logo from './assets/logo.png';

const PrivateRoute = ({ children, adminOnly = false }) => {
  const { isAuthenticated, user, isRestoring } = useAuth();

  if (isRestoring) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', py: 6 }}>
        <CircularProgress />
      </Box>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  if (adminOnly && user?.role !== 'admin') {
    return <Navigate to="/dashboard" replace />;
  }
  return children;
};

function AppContent() {
  const { isAuthenticated, user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [anchorEl, setAnchorEl] = useState(null);
  const [mode, setMode] = useState(localStorage.getItem('themeMode') || 'dark');
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);

  useEffect(() => {
    if (!isAuthenticated) {
      setAnchorEl(null);
      setIsHistoryOpen(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (!location.pathname.startsWith('/dashboard') && isHistoryOpen) {
      setIsHistoryOpen(false);
    }
  }, [location.pathname, isHistoryOpen]);

  useEffect(() => {
    const path = location.pathname;
    let pageTitle = 'App';
    if (path.startsWith('/dashboard')) {
      pageTitle = 'Dashboard';
    } else if (path.startsWith('/admin')) {
      pageTitle = 'Admin Panel';
    } else if (path.startsWith('/login')) {
      pageTitle = 'Login';
    } else if (path.startsWith('/register')) {
      pageTitle = 'Register';
    } else if (path.startsWith('/change-password')) {
      pageTitle = 'Change Password';
    }
    document.title = `Convertor: ${pageTitle}`;
  }, [location.pathname]);

  const toggleHistory = (nextState) => {
    setIsHistoryOpen((prev) => (typeof nextState === 'boolean' ? nextState : !prev));
  };

  const handleMenu = (event) => {
    setAnchorEl(event.currentTarget);
  };

  const handleClose = () => {
    setAnchorEl(null);
  };

  const handleLogout = () => {
    logout();
    handleClose();
    navigate('/login');
  };

  const handleAdminPanelClick = () => {
    handleClose();
    navigate('/admin');
  };

  const handleChangePasswordClick = () => {
    handleClose();
    navigate('/change-password');
  };

  const handleTitleClick = () => {
    navigate('/dashboard');
  };

  const handleThemeChange = () => {
    const newMode = mode === 'light' ? 'dark' : 'light';
    setMode(newMode);
    localStorage.setItem('themeMode', newMode);
  };

  const theme = useMemo(
    () =>
      createTheme({
        palette: {
          mode,
          primary: {
            main: '#0afa9e', // Green accent
          },
          secondary: {
            main: '#e0b0ff', // Lavender accent
          },
          background: {
            default: mode === 'light' ? '#f5f5f5' : '#121212',
            paper: mode === 'light' ? '#ffffff' : '#1e1e1e',
          },
        },
      }),
    [mode],
  );

  const isLoginRoute = location.pathname.startsWith('/login');
  const isRegisterRoute = location.pathname.startsWith('/register');
  const showAuthNav = isAuthenticated && !!user && !isLoginRoute && !isRegisterRoute;

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <AppBar position="static">
        <Toolbar>
          <Box sx={{ display: 'flex', alignItems: 'center', flexGrow: 1 }}>
            <Box
              component="img"
              src={logo}
              alt="Convertor logo"
              sx={{ height: 40, width: 40, mr: 1, cursor: 'pointer' }}
              onClick={handleTitleClick}
            />
            <Typography
              variant="h6"
              component="div"
              sx={{ cursor: 'pointer', mr: 1 }}
              onClick={handleTitleClick}
            >
              CLARITY Convertor
            </Typography>
            {showAuthNav && location.pathname.startsWith('/dashboard') && (
              <IconButton color="inherit" sx={{ ml: 1 }} onClick={() => toggleHistory()}>
                <ChatBubbleOutlineIcon />
              </IconButton>
            )}
          </Box>
          {showAuthNav && (
            <Box sx={{ display: 'flex', alignItems: 'center' }}>
              <IconButton sx={{ ml: 1 }} onClick={handleThemeChange} color="inherit">
                {mode === 'dark' ? <Brightness7Icon /> : <Brightness4Icon />}
              </IconButton>
              <IconButton
                size="large"
                edge="end"
                aria-label="account of current user"
                aria-controls="menu-appbar"
                aria-haspopup="true"
                onClick={handleMenu}
                color="inherit"
              >
                <MenuIcon />
              </IconButton>
              <Menu
                id="menu-appbar"
                anchorEl={anchorEl}
                anchorOrigin={{
                  vertical: 'top',
                  horizontal: 'right',
                }}
                keepMounted
                transformOrigin={{
                  vertical: 'top',
                  horizontal: 'right',
                }}
                open={Boolean(anchorEl)}
                onClose={handleClose}
              >
                <MenuItem onClick={handleClose}>
                  <Typography textAlign="center">Welcome, {user?.username}</Typography>
                </MenuItem>
                {user?.role === 'admin' && (
                  <MenuItem onClick={handleAdminPanelClick}>
                    <Typography textAlign="center">Admin Panel</Typography>
                  </MenuItem>
                )}
                <MenuItem onClick={handleChangePasswordClick}>
                  <Typography textAlign="center">Change Password</Typography>
                </MenuItem>
                <MenuItem onClick={handleLogout}>
                  <Typography textAlign="center">Sign Out</Typography>
                </MenuItem>
              </Menu>
            </Box>
          )}
        </Toolbar>
      </AppBar>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route
          path="/dashboard"
          element={
            <PrivateRoute>
              <Dashboard
                historyOpen={isHistoryOpen}
                onToggleHistory={toggleHistory}
              />
            </PrivateRoute>
          }
        />
        <Route
          path="/admin"
          element={
            <PrivateRoute adminOnly={true}>
              <AdminPanel />
            </PrivateRoute>
          }
        />
        <Route
          path="/change-password"
          element={
            <PrivateRoute>
              <ChangePassword />
            </PrivateRoute>
          }
        />
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </ThemeProvider>
  );
}

function App() {
  return (
    <Router>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </Router>
  );
}

export default App;
