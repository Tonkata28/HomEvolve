import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  // Permanent once the app is uploaded to Google Play.
  appId: 'bg.homevolve.app',
  appName: 'HomEvolve',
  webDir: 'dist',
  android: {
    // The app talks only to its HTTPS API; plain HTTP stays blocked.
    allowMixedContent: false,
  },
};

export default config;
