import apiClient from './apiClient.js';

export const calibrationService = {
  async listSamples({ reviewStatus, activeLearningOnly = false, hardNegativesOnly = false } = {}) {
    const q = new URLSearchParams();
    if (reviewStatus) q.set('review_status', reviewStatus);
    if (activeLearningOnly) q.set('active_learning_only', 'true');
    if (hardNegativesOnly) q.set('hard_negatives_only', 'true');
    const qs = q.toString();
    return apiClient.get(`/api/v1/calibration/samples${qs ? `?${qs}` : ''}`);
  },

  async uploadSample(file, { targetPrompts = [], cameraId = null } = {}) {
    const formData = new FormData();
    formData.append('file', file);
    if (targetPrompts.length > 0) {
      formData.append('target_prompts', targetPrompts.join(','));
    }
    if (cameraId) {
      formData.append('camera_id', cameraId);
    }
    return apiClient.post('/api/v1/calibration/samples/upload', formData);
  },

  async captureLiveSample({ cameraId, targetPrompts = [], filename = 'live_capture.jpg', previewDataUrl = null } = {}) {
    return apiClient.post('/api/v1/calibration/samples', {
      source_type: 'live_capture',
      camera_id: cameraId || null,
      filename,
      preview_data_url: previewDataUrl,
      target_prompts: targetPrompts
    });
  },

  async reviewSample(sampleId, { reviewStatus, reviewedLabels = null }) {
    return apiClient.patch(`/api/v1/calibration/samples/${sampleId}/review`, {
      review_status: reviewStatus,
      ...(reviewedLabels !== null ? { reviewed_labels: reviewedLabels } : {})
    });
  },

  async deleteSample(sampleId) {
    return apiClient.delete(`/api/v1/calibration/samples/${sampleId}`);
  },

  async listTrainingJobs() {
    return apiClient.get('/api/v1/calibration/training-jobs');
  },

  async startTrainingJob(payload) {
    return apiClient.post('/api/v1/calibration/training-jobs', payload);
  },

  async evaluateQualityGate(jobId, payload) {
    return apiClient.post(`/api/v1/calibration/training-jobs/${jobId}/evaluate`, payload);
  }
};

export default calibrationService;
