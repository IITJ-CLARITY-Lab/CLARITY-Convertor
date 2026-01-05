const trimTrailingSlash = (value = '') => value.replace(/\/+$/, '');

const rawBaseUrl = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8000';
const sanitizedBaseUrl = trimTrailingSlash(rawBaseUrl);

const resolveToAbsoluteUrl = (base) => {
    if (!base) {
        return '';
    }
    if (/^https?:\/\//.test(base)) {
        return base;
    }
    if (typeof window === 'undefined' || !window.location?.origin) {
        return base;
    }
    const origin = window.location.origin.replace(/\/+$/, '');
    const normalized = base.startsWith('/') ? base : `/${base}`;
    return `${origin}${normalized}`;
};

const deriveWebSocketBase = () => {
    const customWsBase = process.env.REACT_APP_WS_BASE_URL;
    if (customWsBase) {
        const sanitizedCustom = trimTrailingSlash(customWsBase);
        return sanitizedCustom.startsWith('ws')
            ? sanitizedCustom
            : sanitizedCustom.replace(/^http/, 'ws');
    }

    const absoluteHttpUrl = resolveToAbsoluteUrl(sanitizedBaseUrl);
    if (!absoluteHttpUrl) {
        return '';
    }

    try {
        const parsed = new URL(absoluteHttpUrl);
        parsed.pathname = '';
        parsed.search = '';
        parsed.hash = '';
        parsed.protocol = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
        return trimTrailingSlash(parsed.toString());
    } catch (error) {
        return absoluteHttpUrl.replace(/^http/, 'ws');
    }
};

const normalizedWsBaseUrl = deriveWebSocketBase();

export const API_BASE_URL = trimTrailingSlash(resolveToAbsoluteUrl(sanitizedBaseUrl)) || '';
export const WS_BASE_URL = normalizedWsBaseUrl || '';

if (process.env.NODE_ENV !== 'production') {
    // eslint-disable-next-line no-console
    console.debug('[config] API_BASE_URL:', API_BASE_URL, 'WS_BASE_URL:', WS_BASE_URL);
}

const buildUrl = (base, path = '') => {
    if (!path) {
        return base;
    }
    const normalizedPath = path.startsWith('/') ? path : `/${path}`;
    return `${base}${normalizedPath}`;
};

export const getApiUrl = (path = '') => buildUrl(API_BASE_URL, path);

export const getWebSocketUrl = (path = '') => buildUrl(WS_BASE_URL, path);
