import apiClient from './apiClient.js';

export const onboardingService = {
  async getPublicPlans() {
    return apiClient.get('/api/v1/onboarding/plans');
  },

  async registerFactory(payload) {
    return apiClient.post('/api/v1/onboarding/register-factory', payload);
  },

  async getSubscription() {
    return apiClient.get('/api/v1/onboarding/subscription');
  },

  async checkoutOrSwitchPlan({ targetPlan, provider = 'stripe' }) {
    return apiClient.post('/api/v1/onboarding/subscription/checkout', {
      target_plan: targetPlan,
      provider
    });
  },

  async updateMediaRegion(mediaRegion) {
    return apiClient.patch('/api/v1/onboarding/media-region', { media_region: mediaRegion });
  }
};

export default onboardingService;
