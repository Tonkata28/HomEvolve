import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  // Permanent once the app is uploaded to Google Play.
  appId: 'bg.homevolve.app',
  appName: 'HomEvolve',
  webDir: 'dist',
  server: {
    // Stripe's payment page opens inside the app, so its "back to the app" address
    // (https://localhost/payments/…) lands in the app again instead of the phone's browser.
    allowNavigation: ['checkout.stripe.com'],
  },
  android: {
    // The app talks only to its HTTPS API; plain HTTP stays blocked.
    allowMixedContent: false,
  },
};

export default config;
