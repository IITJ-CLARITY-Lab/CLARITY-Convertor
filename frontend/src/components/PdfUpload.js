import React, { useCallback, useEffect, useState } from 'react';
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
    TextField,
} from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import { useAuth } from '../context/AuthContext';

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
    const { authFetch } = useAuth();

    useEffect(() => {
        setConvertedInfo(initialSummary);
    }, [initialSummary]);

    const resetState = useCallback(() => {
        setSelectedFile(null);
        setConvertedInfo(null);
        setMessage('');
        setMessageSeverity('info');
        setError('');
        setIsProcessing(false);
    }, []);

    const handleFileChange = (event) => {
        const file = event.target.files[0];
        if (file && file.type === 'application/pdf') {
            setSelectedFile(file);
            setConvertedInfo(null);
            setMessage('');
            setMessageSeverity('info');
            setError('');
            setIsProcessing(false);
        } else {
            setSelectedFile(null);
            setConvertedInfo(null);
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
            setMessage('Uploading and converting... this may take a few minutes for large PDFs.');
            setMessageSeverity('info');
            setError('');

            const response = await authFetch('/upload-pdf/', {
                method: 'POST',
                body: formData,
            });

            if (!response.ok) {
                let errorMessage = 'PDF upload failed';
                try {
                    const errorData = await response.json();
                    errorMessage = errorData.detail || errorMessage;
                } catch (parseError) {
                    // fallback to status text if JSON parsing fails
                    errorMessage = response.statusText || errorMessage;
                }
                throw new Error(errorMessage);
            }

            const data = await response.json();
            const info = {
                fileName: selectedFile.name,
                modelName: data.model_name || selectedModel,
            };
            setConvertedInfo(info);
            setSelectedFile(null);
            setMessageSeverity('success');
            setMessage('PDF uploaded and processed successfully!');
            setError('');

            if (onUploadComplete) {
                onUploadComplete({
                    sessionId: data.session_id,
                    modelName: info.modelName,
                    summary: {
                        fileName: info.fileName,
                        modelName: info.modelName,
                        totalPages: null,
                    },
                });
            }
        } catch (err) {
            setError(err.message);
            setMessage('');
        } finally {
            setIsProcessing(false);
        }
    };

    const handleReset = () => {
        resetState();
    };

    const renderModelSelector = () => {
        if (models.length > 0) {
            return (
                <FormControl fullWidth sx={{ mt: 3 }} disabled={modelsLoading}>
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
        }

        return (
            <TextField
                fullWidth
                label="Model"
                placeholder="Enter model name"
                value={selectedModel ?? ''}
                onChange={(event) => onModelChange(event.target.value)}
                sx={{ mt: 3 }}
            />
        );
    };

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

                {!convertedInfo && !readOnly ? (
                    <>
                        <input
                            accept="application/pdf"
                            style={{ display: 'none' }}
                            id="raised-button-file"
                            multiple
                            type="file"
                            onChange={handleFileChange}
                        />
                        <label htmlFor="raised-button-file">
                            <Button variant="contained" component="span" startIcon={<CloudUploadIcon />}>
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
                ) : (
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
                )}

                {modelsLoading && !models.length && (
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
                        Fetching available models...
                    </Typography>
                )}
                {isProcessing && (
                    <Box sx={{ width: '100%', mt: 2 }}>
                        <LinearProgress />
                        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                            Conversion in progress... keep this tab open. Large PDFs can take several minutes.
                        </Typography>
                    </Box>
                )}
                {error && (
                    <Alert severity="error" sx={{ width: '100%', mt: 2 }}>
                        {error}
                    </Alert>
                )}
                {message && (
                    <Alert severity={messageSeverity} sx={{ width: '100%', mt: 2 }}>
                        {message}
                    </Alert>
                )}
            </Box>
        </Container>
    );
};

export default PdfUpload;
