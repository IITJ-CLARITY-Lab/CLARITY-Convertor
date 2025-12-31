import React from 'react';
import {
    Drawer,
    Box,
    Typography,
    IconButton,
    Divider,
    List,
    ListItemButton,
    ListItemText,
    Tooltip,
    CircularProgress,
} from '@mui/material';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import DeleteForeverIcon from '@mui/icons-material/DeleteForever';
import AddIcon from '@mui/icons-material/Add';

export const DRAWER_WIDTH = 320;

const ConversionSidebar = ({
    open,
    onClose,
    sessions,
    activeSessionId,
    newSessionId = '__new__',
    onSelectSession,
    onDeleteSession,
    loadingSessions,
}) => {
    const hasRealSessions = sessions.some((session) => session.id !== newSessionId);

    return (
        <Drawer
            variant="persistent"
            anchor="left"
            open={open}
            sx={{
                '& .MuiDrawer-paper': {
                    width: DRAWER_WIDTH,
                    boxSizing: 'border-box',
                },
            }}
        >
            <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', px: 2, py: 2 }}>
                <Typography variant="h6">Conversations</Typography>
                <Box>
                    <Tooltip title="New Chat">
                        <IconButton size="small" onClick={() => onSelectSession && onSelectSession(newSessionId)}>
                            <AddIcon />
                        </IconButton>
                    </Tooltip>
                    <IconButton onClick={onClose} size="small">
                        <ChevronLeftIcon />
                    </IconButton>
                </Box>
            </Box>
            <Divider />
            {loadingSessions ? (
                <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', p: 3 }}>
                    <CircularProgress size={24} />
                </Box>
            ) : (
                <>
                    {!hasRealSessions && (
                        <Box sx={{ p: 3 }}>
                            <Typography variant="body2" color="text.secondary">
                                No conversions yet. Upload a PDF to get started.
                            </Typography>
                        </Box>
                    )}
                    <List sx={{ py: 0 }}>
                        {sessions.map((session) => {
                            const isActive = session.id === activeSessionId;
                            const isPlaceholder = session.id === newSessionId;
                            return (
                                <ListItemButton
                                    key={session.id}
                                    selected={isActive}
                                    onClick={() => onSelectSession && onSelectSession(session.id)}
                                    sx={{
                                        display: 'flex',
                                        alignItems: 'center',
                                        gap: 1,
                                    }}
                                >
                                    <ListItemText
                                        primary={session.original_pdf_filename}
                                        secondary={
                                            [
                                                session.model_name ? `Model: ${session.model_name}` : null,
                                                session.total_pages != null ? `${session.total_pages} pages` : null,
                                            ]
                                                .filter(Boolean)
                                                .join(' • ')
                                        }
                                        sx={{ mr: 1 }}
                                    />
                                    {!isPlaceholder && (
                                        <Tooltip title="Delete this conversion">
                                            <span>
                                                <IconButton
                                                    edge="end"
                                                    size="small"
                                                    color="error"
                                                    onClick={(event) => {
                                                        event.stopPropagation();
                                                        onDeleteSession && onDeleteSession(session.id);
                                                    }}
                                                >
                                                    <DeleteForeverIcon fontSize="small" />
                                                </IconButton>
                                            </span>
                                        </Tooltip>
                                    )}
                                </ListItemButton>
                            );
                        })}
                    </List>
                </>
            )}
        </Drawer>
    );
};

export default ConversionSidebar;
