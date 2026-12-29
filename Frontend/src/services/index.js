/**
 * Operix Centralized Services Layer
 * 
 * Aggregates all domain API services for easy import across components and hooks.
 * Connecting to the FastAPI backend requires zero changes to UI components.
 */

export { apiClient, API_CONFIG, isMockEnabled } from './apiClient';
export { incidentService } from './incidentService';
export { alertService } from './alertService';
export { eventService } from './eventService';
export { cameraService } from './cameraService';
export { sensorService } from './sensorService';
export { ruleService } from './ruleService';
export { zoneService } from './zoneService';
export { userService } from './userService';
export { analyticsService } from './analyticsService';
export { reportService } from './reportService';
export { assistantService } from './assistantService';
export { factoryService } from './factoryService';
export { authService } from './authService';
export { aiModelService } from './aiModelService';
export { calibrationService } from './calibrationService';
export { onboardingService } from './onboardingService';
export { websocketService, WS_STATUS } from './websocketService';
