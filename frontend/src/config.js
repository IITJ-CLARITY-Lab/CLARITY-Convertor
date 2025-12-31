const rawBaseUrl = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8000';
const sanitizedBaseUrl = rawBaseUrl.replace(/\/+$/, '');

export const API_BASE_URL = sanitizedBaseUrl || '';

export const getApiUrl = (path = '') => {
    if (!path) {
        return API_BASE_URL;
    }
    const normalizedPath = path.startsWith('/') ? path : `/${path}`;
    return `${API_BASE_URL}${normalizedPath}`;
};
