import React, { createContext, useState, useEffect, useContext, useCallback } from 'react';
import { jwtDecode } from 'jwt-decode';

import { getApiUrl } from '../config';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
    const [user, setUser] = useState(null);
    const [isAuthenticated, setIsAuthenticated] = useState(false);
    const [isRestoring, setIsRestoring] = useState(true);

    useEffect(() => {
        const token = localStorage.getItem('access_token');
        if (token) {
            try {
                const decodedToken = jwtDecode(token);
                // Check if token is expired
                if (decodedToken.exp * 1000 > Date.now()) {
                    setUser({ username: decodedToken.sub, role: decodedToken.role }); // Extract role
                    setIsAuthenticated(true);
                } else {
                    localStorage.removeItem('access_token');
                }
            } catch (error) {
                console.error("Failed to decode token:", error);
                localStorage.removeItem('access_token');
            }
        }
        setIsRestoring(false);
    }, []);

    const login = (token) => {
        localStorage.setItem('access_token', token);
        const decodedToken = jwtDecode(token);
        setUser({ username: decodedToken.sub, role: decodedToken.role }); // Extract role
        setIsAuthenticated(true);
        setIsRestoring(false);
    };

    const logout = useCallback(() => {
        localStorage.removeItem('access_token');
        setUser(null);
        setIsAuthenticated(false);
        setIsRestoring(false);
    }, []);

    const authFetch = useCallback(
        async (url, options = {}) => {
            const token = localStorage.getItem('access_token');
            const headers = { ...(options.headers || {}) };
            if (token) {
                headers.Authorization = `Bearer ${token}`;
            }
            const requestUrl = url.startsWith('http') ? url : getApiUrl(url);
            const response = await fetch(requestUrl, { ...options, headers });
            if (response.status === 401 || response.status === 403) {
                logout();
                window.location.href = '/login';
                throw new Error('Session expired. Please sign in again.');
            }
            return response;
        },
        [logout],
    );

    return (
        <AuthContext.Provider value={{ user, isAuthenticated, isRestoring, login, logout, authFetch }}>
            {children}
        </AuthContext.Provider>
    );
};

export const useAuth = () => {
    return useContext(AuthContext);
};
