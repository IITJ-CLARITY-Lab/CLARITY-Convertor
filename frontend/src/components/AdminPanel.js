import React, { useState, useEffect, useCallback } from 'react';
import {
    Typography,
    Container,
    Paper,
    Table,
    TableBody,
    TableCell,
    TableContainer,
    TableHead,
    TableRow,
    Button,
    Switch,
    FormControlLabel,
    Alert,
    Select,
    MenuItem,
} from '@mui/material';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';

const AdminPanel = () => {
    const { user, isAuthenticated, authFetch } = useAuth();
    const navigate = useNavigate();
    const [users, setUsers] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');

    const fetchUsers = useCallback(async () => {
        setLoading(true);
        setError('');
        try {
            const response = await authFetch('http://localhost:8000/admin/users');
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Failed to fetch users');
            }
            const data = await response.json();
            setUsers(data);
        } catch (err) {
            if (err.message.includes('Session expired')) {
                return;
            }
            setError(err.message);
        } finally {
            setLoading(false);
        }
    }, [authFetch]);

    useEffect(() => {
        if (!isAuthenticated || user?.role !== 'admin') {
            navigate('/dashboard'); // Redirect non-admins
            return;
        }
        fetchUsers();
    }, [isAuthenticated, user, navigate, fetchUsers]);

    const handleToggleActive = async (userId, isActive) => {
        setError('');
        try {
            const response = await authFetch(`http://localhost:8000/admin/users/${userId}/activate`, {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ is_active: isActive }),
            });
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Failed to update user status');
            }
            fetchUsers(); // Refresh user list
        } catch (err) {
            if (err.message.includes('Session expired')) {
                return;
            }
            setError(err.message);
        }
    };

    const handleRoleChange = async (targetUser, nextRole) => {
        setError('');
        try {
            const response = await authFetch(`http://localhost:8000/admin/users/${targetUser.id}`, {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    role: nextRole,
                }),
            });
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Failed to update user');
            }
            fetchUsers();
        } catch (err) {
            if (err.message.includes('Session expired')) {
                return;
            }
            setError(err.message);
        }
    };

    const handleDeleteUser = async (userId) => {
        if (!window.confirm('Delete this user? This action cannot be undone.')) {
            return;
        }
        setError('');
        try {
            const response = await authFetch(`http://localhost:8000/admin/users/${userId}`, {
                method: 'DELETE',
            });
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Failed to delete user');
            }
            fetchUsers();
        } catch (err) {
            if (err.message.includes('Session expired')) {
                return;
            }
            setError(err.message);
        }
    };

    if (loading) {
        return (
            <Container maxWidth="md" sx={{ mt: 8 }}>
                <Typography variant="h6">Loading users...</Typography>
            </Container>
        );
    }

    return (
        <Container maxWidth="lg" sx={{ mt: 8 }}>
            <Typography component="h1" variant="h4" gutterBottom>
                Admin Panel - User Management
            </Typography>
            {error && (
                <Alert severity="error" sx={{ mb: 2 }}>
                    {error}
                </Alert>
            )}
            <TableContainer component={Paper}>
                <Table sx={{ minWidth: 650 }} aria-label="simple table">
                    <TableHead>
                        <TableRow>
                            <TableCell>Username</TableCell>
                            <TableCell>Email</TableCell>
                            <TableCell>Role</TableCell>
                            <TableCell align="center">Active</TableCell>
                            <TableCell align="center">Actions</TableCell>
                        </TableRow>
                    </TableHead>
                    <TableBody>
                        {users.map((u) => (
                            <TableRow
                                key={u.id}
                                sx={{ '&:last-child td, &:last-child th': { border: 0 } }}
                            >
                                <TableCell component="th" scope="row">
                                    {u.username}
                                </TableCell>
                                <TableCell>{u.email}</TableCell>
                                <TableCell>
                                    <Select
                                        size="small"
                                        value={u.role}
                                        onChange={(event) => handleRoleChange(u, event.target.value)}
                                        disabled={u.username === user?.username}
                                        sx={{ minWidth: 120 }}
                                    >
                                        <MenuItem value="user">User</MenuItem>
                                        <MenuItem value="admin">Admin</MenuItem>
                                    </Select>
                                </TableCell>
                                <TableCell align="center">
                                    <FormControlLabel
                                        control={
                                            <Switch
                                                checked={u.is_active}
                                                onChange={(e) => handleToggleActive(u.id, e.target.checked)}
                                                name="isActive"
                                                color="primary"
                                            />
                                        }
                                        label={u.is_active ? 'Active' : 'Inactive'}
                                    />
                                </TableCell>
                                <TableCell align="center">
                                    <Button
                                        variant="outlined"
                                        color="error"
                                        size="small"
                                        disabled={u.username === user?.username}
                                        onClick={() => handleDeleteUser(u.id)}
                                    >
                                        Delete
                                    </Button>
                                </TableCell>
                            </TableRow>
                        ))}
                    </TableBody>
                </Table>
            </TableContainer>

        </Container>
    );
};

export default AdminPanel;
