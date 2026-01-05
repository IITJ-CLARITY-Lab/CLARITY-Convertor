import React, { useCallback, useEffect, useState, useRef } from 'react';
import {
    Button,
    Typography,
    Container,
    Box,
    LinearProgress,
    FormControl,
    InputLabel,
    Select,
    MenuItem,
    Alert,
    Paper,
    Grid,
} from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import { useAuth } from '../context/AuthContext';
import { getWebSocketUrl } from '../config';

const formatDuration = (seconds) => {
    if (seconds < 60) return `${Math.round(seconds)}s`;
    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = Math.round(seconds % 60);
    return `${minutes}m ${remainingSeconds}s`;
};

const PdfUpload = ({
    models,
    modelsLoading,
    modelsError,
    selectedModel,
    onModelChange,
    onUploadComplete,
    initialSummary = null,
    readOnly = false,
}) => {
    const [selectedFile, setSelectedFile] = useState(null);
    const [message, setMessage] = useState('');
    const [messageSeverity, setMessageSeverity] = useState('info');
    const [error, setError] = useState('');
    const [isProcessing, setIsProcessing] = useState(false);
    const [convertedInfo, setConvertedInfo] = useState(initialSummary);
    const [sessionId, setSessionId] = useState(null);
    const [sessionWsUrl, setSessionWsUrl] = useState(null);
    const [progress, setProgress] = useState({ processed: 0, total: 0, detail: '', elapsed: 0, eta: 0 });
    
    const { authFetch } = useAuth();
    const ws = useRef(null);
    const convertedInfoRef = useRef(convertedInfo);
    const progressRef = useRef(progress);

    useEffect(() => {
        setConvertedInfo(initialSummary);
    }, [initialSummary]);

    useEffect(() => {
        convertedInfoRef.current = convertedInfo;
    }, [convertedInfo]);

    useEffect(() => {
        progressRef.current = progress;
    }, [progress]);

    useEffect(() => {
        if (!sessionId) return;

        const wsUrl = sessionWsUrl || getWebSocketUrl(`/ws/status/${sessionId}`);
        console.debug('Opening WebSocket connection to', wsUrl);
        ws.current = new WebSocket(wsUrl);

        ws.current.onopen = () => {
            console.log("WebSocket connected");
            setMessage('Connection established. Starting conversion...');
            setMessageSeverity('info');
        };

        ws.current.onmessage = (event) => {
            const data = JSON.parse(event.data);
            
            if (data.status === 'processing') {
                setProgress(prev => ({ ...prev, ...data }));
                setMessage(data.detail || 'Processing...');
            } else if (data.status === 'completed') {
                setMessage('PDF processed successfully!');
                setMessageSeverity('success');
                setIsProcessing(false);
                const latestConvertedInfo = convertedInfoRef.current;
                const latestProgress = progressRef.current;
                if (onUploadComplete && latestConvertedInfo) {
                    onUploadComplete({
                        sessionId: sessionId,
                        modelName: latestConvertedInfo.modelName,
                        summary: { ...latestConvertedInfo, totalPages: latestProgress.total },
                    });
                }
                setSessionId(null); // End session
                setSessionWsUrl(null);
            } else if (data.status === 'error') {
                setError(data.detail || 'An unknown error occurred during conversion.');
                setIsProcessing(false);
                setSessionId(null); // End session
                setSessionWsUrl(null);
            }
        };

        ws.current.onerror = (err) => {
            console.error("WebSocket error:", err);
            setError('WebSocket connection failed. Please try again.');
            setIsProcessing(false);
            setSessionId(null);
            setSessionWsUrl(null);
        };

        ws.current.onclose = () => {
            console.log("WebSocket disconnected");
            // Don't clear session id here, allows for reconnection logic if desired
        };

        // Cleanup on component unmount or session change
        return () => {
            if (ws.current) {
                ws.current.close();
            }
        };
    }, [sessionId, sessionWsUrl, onUploadComplete]);


    const resetState = useCallback(() => {
        setSelectedFile(null);
        setConvertedInfo(null);
        setMessage('');
        setMessageSeverity('info');
        setError('');
        setIsProcessing(false);
        setSessionId(null);
        setSessionWsUrl(null);
        setProgress({ processed: 0, total: 0, detail: '', elapsed: 0, eta: 0 });
        if (ws.current) {
            ws.current.close();
        }
    }, []);

    const handleFileChange = (event) => {
        const file = event.target.files[0];
        if (file && file.type === 'application/pdf') {
            resetState();
            setSelectedFile(file);
        } else {
            setSelectedFile(null);
            setError('Please select a PDF file.');
        }
    };

    const handleUpload = async () => {
        if (!selectedFile) {
            setError('No file selected.');
            return;
        }
        if (!selectedModel) {
            setError('No model selected.');
            return;
        }

        const formData = new FormData();
        formData.append('file', selectedFile);
        formData.append('model_name', selectedModel);

        try {
            setIsProcessing(true);
            setMessage('Uploading PDF...');
            setMessageSeverity('info');
            setError('');

            const response = await authFetch('/upload-pdf/', {
                method: 'POST',
                body: formData,
            });

            if (!response.ok) {
                const errorData = await response.json().catch(() => null);
                throw new Error(errorData?.detail || 'PDF upload failed');
            }

            const data = await response.json();
            setConvertedInfo({
                fileName: selectedFile.name,
                modelName: data.model_name || selectedModel,
            });
            setMessage('Upload complete. Initializing conversion...');
            setSessionWsUrl(data.ws_url || null);
            setSessionId(data.session_id); // This will trigger the useEffect to connect WebSocket

        } catch (err) {
            setError(err.message);
            setMessage('');
            setIsProcessing(false);
        }
    };

    const handleReset = () => {
        resetState();
    };

    const renderModelSelector = () => (
        <FormControl fullWidth sx={{ mt: 3 }} disabled={modelsLoading || isProcessing}>
            <InputLabel id="model-select-label">Model</InputLabel>
            <Select
                labelId="model-select-label"
                label="Model"
                value={selectedModel ?? ''}
                onChange={(event) => onModelChange(event.target.value)}
            >
                {models.map((model) => (
                    <MenuItem key={model} value={model}>
                        {model}
                    </MenuItem>
                ))}
            </Select>
        </FormControl>
    );

    const renderUploadForm = () => (
        <>
            <input
                accept="application/pdf"
                style={{ display: 'none' }}
                id="raised-button-file"
                type="file"
                onChange={handleFileChange}
                disabled={isProcessing}
            />
            <label htmlFor="raised-button-file">
                <Button variant="contained" component="span" startIcon={<CloudUploadIcon />} disabled={isProcessing}>
                    {selectedFile ? selectedFile.name : 'Select PDF File'}
                </Button>
            </label>
            {selectedFile && (
                <Typography variant="body2" sx={{ mt: 2 }}>
                    Selected: {selectedFile.name}
                </Typography>
            )}
            {renderModelSelector()}
            <Button
                variant="contained"
                color="primary"
                onClick={handleUpload}
                disabled={!selectedFile || !selectedModel || isProcessing}
                sx={{ mt: 3 }}
            >
                Upload and Convert
            </Button>
        </>
    );

    const renderProcessingView = () => {
        const progressValue = progress.total > 0 ? (progress.processed / progress.total) * 100 : 0;
        return (
            <Box component={Paper} sx={{ width: '100%', p: 2 }}>
                <Typography variant="h6" gutterBottom>Conversion in Progress</Typography>
                <Typography variant="body1" sx={{ mt: 1 }}>
                    File: {selectedFile?.name || 'Unavailable'}
                </Typography>
                <Box sx={{ my: 2 }}>
                    <LinearProgress variant="determinate" value={progressValue} />
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                        {progress.detail || 'Initializing...'} ({progress.processed} / {progress.total} pages)
                    </Typography>
                </Box>
                <Grid container spacing={2}>
                    <Grid item xs={6}>
                        <Typography variant="body2">Elapsed Time: {formatDuration(progress.elapsed)}</Typography>
                    </Grid>
                    <Grid item xs={6}>
                        <Typography variant="body2">Est. Remaining: {formatDuration(progress.eta)}</Typography>
                    </Grid>
                </Grid>
                <Alert severity="info" sx={{ mt: 2 }}>
                    This process is running on the server. You can safely close this window and the conversion will continue.
                </Alert>
            </Box>
        );
    };

    const renderReadOnlyView = () => (
         <Box sx={{ width: '100%' }}>
            <Typography variant="h6">Conversion Details</Typography>
            {!convertedInfo ? (
                <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                    Select a conversation from the history panel to view its output.
                </Typography>
            ) : (
                <>
                    <Typography variant="body1" sx={{ mt: 1 }}>
                        File: {convertedInfo.fileName || 'Unavailable'}
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                        Model: {convertedInfo.modelName || 'Not specified'}
                    </Typography>
                    {typeof convertedInfo.totalPages === 'number' && (
                        <Typography variant="body2" color="text.secondary">
                            Pages processed: {convertedInfo.totalPages}
                        </Typography>
                    )}
                </>
            )}
            {!readOnly && (
                <Button
                    variant="contained"
                    startIcon={<RestartAltIcon />}
                    sx={{ mt: 3 }}
                    onClick={handleReset}
                >
                    Start New Conversion
                </Button>
            )}
        </Box>
    );

    return (
        <Container maxWidth="md">
            <Box
                sx={{
                    marginTop: 4,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    p: 3,
                    border: '1px dashed grey',
                    borderRadius: '8px',
                }}
            >
                <Typography component="h1" variant="h5" gutterBottom>
                    Upload PDF for Conversion
                </Typography>

                {modelsError && (
                    <Alert severity="warning" sx={{ width: '100%', mb: 2 }}>
                        {modelsError}
                    </Alert>
                )}

                {readOnly && !isProcessing ? renderReadOnlyView() : null}
                {!readOnly && !isProcessing ? renderUploadForm() : null}
                {isProcessing ? renderProcessingView() : null}

                {modelsLoading && !models.length && (
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
                        Fetching available models...
                    </Typography>
                )}
                
                {error && (
                    <Alert severity="error" sx={{ width: '100%', mt: 2 }}>
                        {error}
                    </Alert>
                )}
                {message && !isProcessing && (
                    <Alert severity={messageSeverity} sx={{ width: '100%', mt: 2 }}>
                        {message}
                    </Alert>
                )}
            </Box>
        </Container>
    );
};

export default PdfUpload;
