import { ReactNode } from 'react';
import { Navigate, Route, Routes } from 'react-router';
import { useAuth } from './features/auth/auth-context';
import { ForgotPasswordScreen } from './features/auth/ForgotPasswordScreen';
import { LoginScreen } from './features/auth/LoginScreen';
import { RegisterScreen } from './features/auth/RegisterScreen';
import { ResetPasswordScreen } from './features/auth/ResetPasswordScreen';
import { SplashScreen } from './features/auth/SplashScreen';
import { VerifyEmailLinkScreen } from './features/auth/VerifyEmailLinkScreen';
import { VerifyEmailSentScreen } from './features/auth/VerifyEmailSentScreen';
import { JoinCodeScreen } from './features/buildings/JoinCodeScreen';
import { JoinRequestScreen } from './features/buildings/JoinRequestScreen';
import { MyBuildingsScreen } from './features/buildings/MyBuildingsScreen';
import { DeleteAccountInfoScreen, PrivacyScreen, TermsScreen } from './features/legal/LegalScreens';

/** Route table. Signed-out screens redirect to home once a session exists, and vice versa. */
export function App() {
  const auth = useAuth();

  if (auth.status === 'loading') {
    return <SplashScreen />;
  }

  return (
    <Routes>
      <Route path="/login" element={<SignedOutOnly><LoginScreen /></SignedOutOnly>} />
      <Route path="/register" element={<SignedOutOnly><RegisterScreen /></SignedOutOnly>} />
      <Route path="/verify-email-sent" element={<SignedOutOnly><VerifyEmailSentScreen /></SignedOutOnly>} />
      <Route path="/forgot-password" element={<SignedOutOnly><ForgotPasswordScreen /></SignedOutOnly>} />
      <Route path="/reset-password" element={<SignedOutOnly><ResetPasswordScreen /></SignedOutOnly>} />

      {/* Opened from the e-mail link; works whether or not someone is signed in. */}
      <Route path="/verify-email" element={<VerifyEmailLinkScreen />} />

      {/* Public pages required by Google Play. */}
      <Route path="/privacy" element={<PrivacyScreen />} />
      <Route path="/terms" element={<TermsScreen />} />
      <Route path="/delete-account" element={<DeleteAccountInfoScreen />} />

      <Route path="/home" element={<SignedInOnly><MyBuildingsScreen /></SignedInOnly>} />
      <Route path="/join" element={<SignedInOnly><JoinCodeScreen /></SignedInOnly>} />
      <Route path="/join/request" element={<SignedInOnly><JoinRequestScreen /></SignedInOnly>} />
      <Route path="*" element={<Navigate to={auth.status === 'signedIn' ? '/home' : '/login'} replace />} />
    </Routes>
  );
}

function SignedOutOnly({ children }: { children: ReactNode }) {
  const auth = useAuth();
  return auth.status === 'signedIn' ? <Navigate to="/home" replace /> : children;
}

function SignedInOnly({ children }: { children: ReactNode }) {
  const auth = useAuth();
  return auth.status === 'signedIn' ? children : <Navigate to="/login" replace />;
}
