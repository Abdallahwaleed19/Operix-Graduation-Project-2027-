import apiClient from './apiClient.js';

export const aiModelService = {
  async listModels(activeOnly = false) {
    const q = activeOnly ? '?active_only=true' : '';
    return apiClient.get(`/api/v1/ai-models${q}`);
  },

  async validateHandover(payload) {
    return apiClient.post('/api/v1/ai-models/validate-handover', payload);
  },

  async registerModel(payload) {
    return apiClient.post('/api/v1/ai-models', payload);
  },

  async uploadModelWeights(file, metadata = {}) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('name', metadata.name || file.name.replace(/\.(pt|onnx)$/i, ''));
    formData.append('version', metadata.version || '1.0.0');
    formData.append('task_type', metadata.task_type || 'generic_custom');
    formData.append('confidence_threshold', String(metadata.confidence_threshold ?? 0.45));
    formData.append('iou_threshold', String(metadata.iou_threshold ?? 0.5));
    formData.append('imgsz', String(metadata.imgsz ?? 640));
    formData.append('target_fps', String(metadata.target_fps ?? 3.0));
    if (metadata.ultralytics_version) {
      formData.append('ultralytics_version', metadata.ultralytics_version);
    }
    formData.append('class_map_json', JSON.stringify(metadata.class_map_json || {}));
    formData.append('evaluation_metrics', JSON.stringify(metadata.evaluation_metrics || {}));
    return apiClient.post('/api/v1/ai-models/upload', formData);
  },

  async updateModel(modelId, updates) {
    return apiClient.patch(`/api/v1/ai-models/${modelId}`, updates);
  },

  async deleteModel(modelId) {
    return apiClient.delete(`/api/v1/ai-models/${modelId}`);
  },

  async getCameraAssignments(cameraId) {
    return apiClient.get(`/api/v1/ai-models/cameras/${cameraId}/assignments`);
  },

  async saveCameraAssignments(cameraId, assignments) {
    return apiClient.put(`/api/v1/ai-models/cameras/${cameraId}/assignments`, { assignments });
  }
};

export default aiModelService;
