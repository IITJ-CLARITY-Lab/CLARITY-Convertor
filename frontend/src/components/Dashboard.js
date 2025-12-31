import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
    Typography,
    Container,
    Box,
    Alert,
    CircularProgress,
    Accordion,
    AccordionSummary,
    AccordionDetails,
    Paper,
    IconButton,
    Tooltip,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import { useAuth } from '../context/AuthContext';
import PdfUpload from './PdfUpload';
import ConversionSidebar, { DRAWER_WIDTH } from './ConversionSidebar';

const NEW_SESSION_ID = '__new__';
const STORAGE_PREFIX = 'clarity_dashboard_';
const STORAGE_KEYS = {
    activeSessionId: `${STORAGE_PREFIX}active_session_id`,
    selectedModel: `${STORAGE_PREFIX}selected_model`,
    lastUploadSummary: `${STORAGE_PREFIX}upload_summary`,
};

const readCachedSummary = () => {
    const cached = localStorage.getItem(STORAGE_KEYS.lastUploadSummary);
    if (!cached) {
        return null;
    }
    try {
        return JSON.parse(cached);
    } catch (error) {
        console.warn('Failed to parse cached upload summary', error);
        return null;
    }
};

const writeCachedSummary = (summary) => {
    if (!summary) {
        localStorage.removeItem(STORAGE_KEYS.lastUploadSummary);
        return;
    }
    localStorage.setItem(STORAGE_KEYS.lastUploadSummary, JSON.stringify(summary));
};

const Dashboard = ({ historyOpen, onToggleHistory }) => {
    const { authFetch } = useAuth();
    const [sessions, setSessions] = useState([]);
    const [activeSessionId, setActiveSessionId] = useState(() => localStorage.getItem(STORAGE_KEYS.activeSessionId));
    const [activeOutputs, setActiveOutputs] = useState([]);
    const [activeSessionMeta, setActiveSessionMeta] = useState(readCachedSummary);
    const [loadingSessions, setLoadingSessions] = useState(false);
    const [loadingOutputs, setLoadingOutputs] = useState(false);
    const [error, setError] = useState('');
    const [models, setModels] = useState([]);
    const [modelsError, setModelsError] = useState('');
    const [modelsLoading, setModelsLoading] = useState(false);
    const [selectedModel, setSelectedModel] = useState(() => localStorage.getItem(STORAGE_KEYS.selectedModel) || '');
    const [uploadInstanceKey, setUploadInstanceKey] = useState(0);
    const activeSessionIdRef = useRef(activeSessionId);

    const resetActiveSession = useCallback(() => {
        setActiveSessionId(null);
        activeSessionIdRef.current = null;
        setActiveOutputs([]);
        setActiveSessionMeta(null);
        writeCachedSummary(null);
    }, []);

    useEffect(() => {
        activeSessionIdRef.current = activeSessionId;
    }, [activeSessionId]);

    const fetchSessionDetail = useCallback(
        async (sessionId) => {
            if (!sessionId) {
                resetActiveSession();
                return;
            }
            setLoadingOutputs(true);
            setError('');
            try {
                const response = await authFetch(`/conversions/${sessionId}`);
                if (!response.ok) {
                    const errorData = await response.json();
                    throw new Error(errorData.detail || 'Failed to load conversion details');
                }
                const data = await response.json();
                const sessionMeta = {
                    fileName: data.original_pdf_filename,
                    modelName: data.model_name,
                    totalPages: data.total_pages,
                    sessionId,
                };
                setActiveOutputs(data.page_outputs || []);
                setActiveSessionMeta(sessionMeta);
                setActiveSessionId(sessionId);
                activeSessionIdRef.current = sessionId;
                writeCachedSummary(sessionMeta);
            } catch (err) {
                if (err.message.includes('Session expired')) {
                    return;
                }
                setError(err.message);
                resetActiveSession();
            } finally {
                setLoadingOutputs(false);
            }
        },
        [authFetch, resetActiveSession],
    );

    const fetchSessions = useCallback(
        async (sessionToSelect = null) => {
            setLoadingSessions(true);
            setError('');
            try {
                const response = await authFetch('/conversions');
                if (!response.ok) {
                    const errorData = await response.json();
                    throw new Error(errorData.detail || 'Failed to load conversions');
                }
                const data = await response.json();
                setSessions(data);
                if (data.length === 0) {
                    resetActiveSession();
                    return;
                }

                const targetSessionId = sessionToSelect ?? activeSessionIdRef.current;
                if (targetSessionId) {
                    const exists = data.some((item) => item.id === targetSessionId);
                    if (exists) {
                        await fetchSessionDetail(targetSessionId);
                        return;
                    }
                }

                resetActiveSession();
            } catch (err) {
                if (err.message.includes('Session expired')) {
                    return;
                }
                setError(err.message);
            } finally {
                setLoadingSessions(false);
            }
        },
        [authFetch, fetchSessionDetail, resetActiveSession],
    );

    useEffect(() => {
        fetchSessions();
    }, [fetchSessions]);

    useEffect(() => {
        const loadModels = async () => {
            setModelsLoading(true);
            setModelsError('');
            try {
                const response = await authFetch('/ollama/models');
                if (!response.ok) {
                    const errorData = await response.json();
                    throw new Error(errorData.detail || 'Failed to fetch models');
                }
                const data = await response.json();
                setModels(data);
                setSelectedModel((current) => {
                    if (current && data.includes(current)) {
                        return current;
                    }
                    return data[0] || '';
                });
            } catch (err) {
                if (err.message.includes('Session expired')) {
                    return;
                }
                setModelsError(err.message);
                setModels([]);
                setSelectedModel('');
            } finally {
                setModelsLoading(false);
            }
        };

        loadModels();
    }, [authFetch]);

    useEffect(() => {
        if (activeSessionId) {
            localStorage.setItem(STORAGE_KEYS.activeSessionId, activeSessionId);
        } else {
            localStorage.removeItem(STORAGE_KEYS.activeSessionId);
        }
    }, [activeSessionId]);

    useEffect(() => {
        if (selectedModel) {
            localStorage.setItem(STORAGE_KEYS.selectedModel, selectedModel);
        } else {
            localStorage.removeItem(STORAGE_KEYS.selectedModel);
        }
    }, [selectedModel]);

    const handleSelectSession = async (sessionId) => {
        if (sessionId === NEW_SESSION_ID) {
            resetActiveSession();
            setSelectedModel((current) => {
                if (current) {
                    return current;
                }
                return models.length > 0 ? models[0] : '';
            });
            setUploadInstanceKey((value) => value + 1); // remount upload widget
            return;
        }
        await fetchSessionDetail(sessionId);
    };

    const handleDeleteSession = async (sessionId) => {
        if (!window.confirm('Delete this conversion?')) {
            return;
        }
        setError('');
        try {
            const response = await authFetch(`/conversions/${sessionId}`, {
                method: 'DELETE',
            });
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Failed to delete conversion');
            }
            if (sessionId === activeSessionIdRef.current) {
                resetActiveSession();
            }
            await fetchSessions();
        } catch (err) {
            if (err.message.includes('Session expired')) {
                return;
            }
            setError(err.message);
        }
    };

    const handleUploadComplete = async ({ sessionId, modelName, summary }) => {
        setSelectedModel((current) => modelName || current);
        if (summary) {
            const sessionMeta = {
                ...summary,
                sessionId,
            };
            setActiveSessionMeta(sessionMeta);
            writeCachedSummary(sessionMeta);
        }
        await fetchSessions(sessionId);
    };

    const CopyButton = ({ value }) => (
        <Tooltip title="Copy to clipboard">
            <IconButton
                size="small"
                onClick={async (event) => {
                    event.stopPropagation();
                    try {
                        await navigator.clipboard.writeText(value || '');
                    } catch (copyError) {
                        console.error('Failed to copy text', copyError);
                    }
                }}
            >
                <ContentCopyIcon fontSize="inherit" />
            </IconButton>
        </Tooltip>
    );

    const sidebarSessions = useMemo(() => {
        const draftSession = {
            id: NEW_SESSION_ID,
            original_pdf_filename: 'New Chat',
            status: 'draft',
            total_pages: null,
            model_name: selectedModel || (models.length > 0 ? models[0] : ''),
        };
        return [draftSession, ...sessions];
    }, [sessions, selectedModel, models]);

    const activeSidebarId = activeSessionId ?? NEW_SESSION_ID;
    const isNewChat = !activeSessionId;
    const currentSummary = !isNewChat ? activeSessionMeta : null;

    return (
        <>
            <ConversionSidebar
                open={historyOpen}
                onClose={() => onToggleHistory(false)}
                sessions={sidebarSessions}
                activeSessionId={activeSidebarId}
                newSessionId={NEW_SESSION_ID}
                onSelectSession={handleSelectSession}
                onDeleteSession={handleDeleteSession}
                loadingSessions={loadingSessions}
            />
            <Container
                maxWidth="lg"
                sx={(theme) => ({
                    transition: theme.transitions.create('margin', {
                        easing: theme.transitions.easing.sharp,
                        duration: theme.transitions.duration.leavingScreen,
                    }),
                    marginLeft: historyOpen ? `${DRAWER_WIDTH}px` : 0,
                })}
            >
            <Box
                sx={{
                    marginTop: 8,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    width: '100%',
                }}
            >
                {error && (
                    <Alert severity="error" sx={{ mb: 3, width: '100%' }}>
                        {error}
                    </Alert>
                )}
                <Box sx={{ width: '100%' }}>
                    <PdfUpload
                        key={uploadInstanceKey}
                        models={models}
                        modelsLoading={modelsLoading}
                        modelsError={modelsError}
                        selectedModel={selectedModel}
                        onModelChange={setSelectedModel}
                        onUploadComplete={handleUploadComplete}
                        initialSummary={currentSummary}
                        readOnly={!isNewChat}
                    />
                </Box>
                <Box sx={{ mt: 4, width: '100%' }}>
                    {loadingSessions && sessions.length === 0 ? (
                        <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
                            <CircularProgress />
                        </Box>
                    ) : loadingOutputs ? (
                        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', py: 4 }}>
                            <CircularProgress sx={{ mr: 2 }} />
                            <Typography variant="body2">Loading conversion details...</Typography>
                        </Box>
                    ) : activeOutputs.length === 0 ? (
                        <Typography variant="body2" color="text.secondary">
                            {sessions.length === 0
                                ? 'No conversions yet. Upload a PDF to view results.'
                                : 'Select a conversion from the history panel to view its pages.'}
                        </Typography>
                    ) : (
                        <Box>
                            {activeSessionMeta && (
                                <Box sx={{ mb: 2 }}>
                                    <Typography variant="subtitle1">
                                        File: {activeSessionMeta.fileName}
                                    </Typography>
                                    <Typography variant="subtitle2" color="text.secondary">
                                        Model: {activeSessionMeta.modelName || 'Not specified'}
                                    </Typography>
                                    {typeof activeSessionMeta.totalPages === 'number' && (
                                        <Typography variant="subtitle2" color="text.secondary">
                                            Pages: {activeSessionMeta.totalPages}
                                        </Typography>
                                    )}
                                </Box>
                            )}
                            {activeOutputs.map((output) => (
                                <Accordion key={output.id} sx={{ mb: 2 }}>
                                    <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                                        <Typography variant="subtitle1">Page {output.page_number}</Typography>
                                    </AccordionSummary>
                                    <AccordionDetails>
                                        {(() => {
                                            const structured = output.json_output || {};
                                            const {
                                                page_title: latexTitle,
                                                sub_heading: latexSubHeading,
                                                page_text: latexBody,
                                                equations,
                                                source_text: extractedText,
                                            } = structured;

                                            const renderSection = (label, value) => {
                                                if (!value) {
                                                    return null;
                                                }
                                                return (
                                                    <Box key={label} sx={{ mb: 2 }}>
                                                        <Box sx={{ display: 'flex', alignItems: 'center' }}>
                                                            <Typography variant="subtitle2" sx={{ mr: 1 }}>
                                                                {label}
                                                            </Typography>
                                                            <CopyButton value={value} />
                                                        </Box>
                                                        <Paper
                                                            variant="outlined"
                                                            sx={{
                                                                p: 2,
                                                                backgroundColor: 'background.default',
                                                            }}
                                                        >
                                                            <Typography
                                                                variant="body2"
                                                                component="pre"
                                                                sx={{
                                                                    whiteSpace: 'pre-wrap',
                                                                    wordBreak: 'break-word',
                                                                    m: 0,
                                                                    fontFamily: 'monospace',
                                                                }}
                                                            >
                                                                {value}
                                                            </Typography>
                                                        </Paper>
                                                    </Box>
                                                );
                                            };

                                            const renderedSections = [
                                                renderSection('page_title', latexTitle),
                                                renderSection('sub_heading', latexSubHeading),
                                                renderSection('page_text', latexBody),
                                            ];

                                            if (equations && typeof equations === 'object' && Object.keys(equations).length > 0) {
                                                renderedSections.push(
                                                    <Box key="equations" sx={{ mb: 2 }}>
                                                        <Typography variant="subtitle2" sx={{ mb: 1 }}>
                                                            equations
                                                        </Typography>
                                                        {Object.entries(equations).map(([eqKey, eqValue]) => {
                                                            const latexValue =
                                                                eqValue && typeof eqValue === 'object' ? eqValue.latex : '';
                                                            const textValue =
                                                                eqValue && typeof eqValue === 'object' ? eqValue.text : '';

                                                            return (
                                                                <Paper
                                                                    key={eqKey}
                                                                    variant="outlined"
                                                                    sx={{
                                                                        p: 2,
                                                                        backgroundColor: 'background.default',
                                                                        mb: 1,
                                                                    }}
                                                                >
                                                                    <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                                                                        <Typography variant="subtitle2" sx={{ mr: 1 }}>
                                                                            Equation {eqKey}
                                                                        </Typography>
                                                                        {latexValue ? <CopyButton value={latexValue} /> : null}
                                                                    </Box>
                                                                    {latexValue ? (
                                                                        <Typography
                                                                            variant="body2"
                                                                            component="pre"
                                                                            sx={{
                                                                                whiteSpace: 'pre-wrap',
                                                                                wordBreak: 'break-word',
                                                                                m: 0,
                                                                                fontFamily: 'monospace',
                                                                            }}
                                                                        >
                                                                            {latexValue}
                                                                        </Typography>
                                                                    ) : null}
                                                                    {textValue ? (
                                                                        <Box sx={{ display: 'flex', alignItems: 'center', mt: 1 }}>
                                                                            <Typography
                                                                                variant="body2"
                                                                                sx={{
                                                                                    fontStyle: 'italic',
                                                                                    mr: 1,
                                                                                }}
                                                                            >
                                                                                {textValue}
                                                                            </Typography>
                                                                            <CopyButton value={textValue} />
                                                                        </Box>
                                                                    ) : null}
                                                                </Paper>
                                                            );
                                                        })}
                                                    </Box>,
                                                );
                                            }

                                            if (extractedText) {
                                                renderedSections.push(
                                                    <Box key="source_text" sx={{ mb: 2 }}>
                                                        <Box sx={{ display: 'flex', alignItems: 'center' }}>
                                                            <Typography variant="subtitle2" sx={{ mr: 1 }}>
                                                                source_text
                                                            </Typography>
                                                            <CopyButton value={extractedText} />
                                                        </Box>
                                                        <Paper
                                                            variant="outlined"
                                                            sx={{
                                                                p: 2,
                                                                backgroundColor: 'background.default',
                                                                maxHeight: 240,
                                                                overflow: 'auto',
                                                            }}
                                                        >
                                                            <Typography
                                                                variant="body2"
                                                                component="pre"
                                                                sx={{
                                                                    whiteSpace: 'pre-wrap',
                                                                    wordBreak: 'break-word',
                                                                    m: 0,
                                                                }}
                                                            >
                                                                {extractedText}
                                                            </Typography>
                                                        </Paper>
                                                    </Box>,
                                                );
                                            }

                                            if (renderedSections.every((section) => section === null)) {
                                                return (
                                                    <Typography variant="body2" color="text.secondary">
                                                        No structured output available for this page.
                                                    </Typography>
                                                );
                                            }

                                            return renderedSections;
                                        })()}
                                    </AccordionDetails>
                                </Accordion>
                            ))}
                        </Box>
                    )}
                </Box>
            </Box>
            </Container>
        </>
    );
};

export default Dashboard;
