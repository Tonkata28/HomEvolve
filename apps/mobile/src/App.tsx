import { ReactNode, useEffect, useState, lazy, Suspense } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router';
import { DesktopSidebar } from './components/DesktopSidebar';
import { UnlockScreen } from './features/access/UnlockScreen';
import { useAuth } from './features/auth/auth-context';
import { NotificationsScreen } from './features/notifications/NotificationsScreen';
import { OpenNotificationScreen, PushBridge } from './features/notifications/push-ui';
import { DocumentsScreen, OffersScreen, ShelfScreen } from './features/documents/DocumentsScreens';
import {
  PlaceScreen,
  ServiceCategoryScreen,
  ServicesScreen,
} from './features/services/ServicesScreens';
import {
  AboutScreen,
  BuildingScreen,
  UnitPeopleScreen,
  UnitRegisterScreen,
  UnitScreen,
  StructureScreen,
} from './features/building/BuildingScreens';
import {
  DevicesScreen,
  ChangeHistoryScreen,
  PeopleRegisterScreen,
  SupportScreen,
} from './features/building/RegisterScreens';
import { DossierScreen } from './features/building/Dossier';
import { ForgotPasswordScreen } from './features/auth/ForgotPasswordScreen';
import { LoginScreen } from './features/auth/LoginScreen';
import { RegisterScreen } from './features/auth/RegisterScreen';
import { ResetPasswordScreen } from './features/auth/ResetPasswordScreen';
import { FirstStepsTracker } from './features/home/FirstSteps';
import { InviteNeighboursScreen } from './features/home/InviteNeighboursScreen';
import { OfflineBanner, OfflineScreen } from './features/auth/OfflineScreen';
import { SplashScreen } from './features/auth/SplashScreen';
import { VerifyEmailLinkScreen } from './features/auth/VerifyEmailLinkScreen';
import { VerifyEmailSentScreen } from './features/auth/VerifyEmailSentScreen';
import { BuildingCreatedScreen } from './features/buildings/create/BuildingCreatedScreen';
import { CreateBuildingScreen } from './features/buildings/create/CreateBuildingScreen';
import { InviteScreen } from './features/buildings/create/InviteScreen';
import { JoinCodeScreen } from './features/buildings/JoinCodeScreen';
import { AddUnitScreen, JoinRequestScreen } from './features/buildings/JoinRequestScreen';
import { MyBuildingsScreen } from './features/buildings/MyBuildingsScreen';
import {
  CashBookScreen,
  CashExpenseScreen,
  CashIncomeScreen,
  ReceiptScreen,
} from './features/finance/CashScreens';
import { ControllerScreen, ExpenseScreen } from './features/finance/ExpenseScreens';
import {
  FeeRuleEditScreen,
  FeeRulesScreen,
  GeneralRuleScreen,
} from './features/finance/FeeRulesScreens';
import { HistoryScreen, ReportsScreen, UnpaidScreen } from './features/finance/FinanceSubScreens';
import { FeePayersScreen } from './features/finance/FeePayersScreen';
import { FinanceScreen } from './features/finance/FinanceScreen';
import { PaymentReturnScreen, PayScreen } from './features/finance/PaymentScreens';
import { AnnouncementScreen, WithdrawalsScreen } from './features/community/CommunityManagement';
import { CommunityScreen } from './features/community/CommunityScreen';
import { ContactsScreen, NewConversationScreen } from './features/community/ContactsScreens';
import { ConversationScreen, DirectChatScreen } from './features/community/ConversationScreen';
import { CreateGroupScreen } from './features/community/CreateGroupScreen';
import { NewMeetingScreen, ProtocolScreen } from './features/community/MeetingScreens';
import { NewPollScreen } from './features/community/PollsTab';
import { SharingScreen } from './features/community/SharingScreen';
import { NewSignalScreen } from './features/community/SignalsTab';
import { BuildingHomeScreen } from './features/home/BuildingHomeScreen';
import { HelpScreen } from './features/home/HelpScreen';
import {
  DeleteBuildingScreen,
  EntrancesScreen,
  JoinRequestsScreen,
  ManagementScreen,
} from './features/home/ManagementScreens';
import { DeleteAccountInfoScreen, PrivacyScreen, TermsScreen } from './features/legal/LegalScreens';
import {
  DeleteAccountScreen,
  EditProfileScreen,
  NotificationSettingsScreen,
  PasswordScreen,
  PhoneScreen,
  ProfileScreen,
  VerifyProfileScreen,
} from './features/profile/ProfileScreens';
import { refreshSession } from './lib/api-client';
import { useRealtime } from './lib/realtime';
import { clearReturnTo, peekReturnTo, peekSignOutNotice, rememberReturnTo } from './lib/return-to';

/** Route table. Signed-out screens redirect to home once a session exists, and vice versa. */
const MeetingRoomScreen = lazy(() => import('./features/community/MeetingRoomScreen'));

function OfflineStart() {
  const [retrying, setRetrying] = useState(false);
  return (
    <OfflineScreen
      retrying={retrying}
      onRetry={() => {
        setRetrying(true);
        // A success is announced to the auth provider, which opens the app.
        void refreshSession()
          .catch(() => null)
          .finally(() => setRetrying(false));
      }}
    />
  );
}

export function App() {
  const auth = useAuth();
  // The real-time line is open while someone is signed in (lib/realtime.ts).
  useRealtime(auth.status === 'signedIn');

  if (auth.status === 'loading') {
    return <SplashScreen />;
  }
  if (auth.status === 'offline') {
    return <OfflineStart />;
  }

  return (
    <>
      {/* Push on this device follows the signed-in account; a tapped message opens its place. */}
      <PushBridge />
      {auth.status === 'signedIn' && <DesktopSidebar />}
      <OfflineBanner />
      <FirstStepsTracker />
      <Routes>
        <Route
          path="/login"
          element={
            <SignedOutOnly>
              <LoginScreen />
            </SignedOutOnly>
          }
        />
        <Route
          path="/register"
          element={
            <SignedOutOnly>
              <RegisterScreen />
            </SignedOutOnly>
          }
        />
        <Route
          path="/verify-email-sent"
          element={
            <SignedOutOnly>
              <VerifyEmailSentScreen />
            </SignedOutOnly>
          }
        />
        <Route
          path="/forgot-password"
          element={
            <SignedOutOnly>
              <ForgotPasswordScreen />
            </SignedOutOnly>
          }
        />
        <Route
          path="/reset-password"
          element={
            <SignedOutOnly>
              <ResetPasswordScreen />
            </SignedOutOnly>
          }
        />

        {/* Opened from the e-mail link; works whether or not someone is signed in. */}
        <Route path="/verify-email" element={<VerifyEmailLinkScreen />} />

        {/* Public pages required by Google Play. */}
        <Route path="/privacy" element={<PrivacyScreen />} />
        <Route path="/terms" element={<TermsScreen />} />
        <Route path="/delete-account" element={<DeleteAccountInfoScreen />} />

        <Route
          path="/profile"
          element={
            <SignedInOnly>
              <ProfileScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/notifications"
          element={
            <SignedInOnly>
              <NotificationsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/notifications/open"
          element={
            <SignedInOnly>
              <OpenNotificationScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/profile/delete"
          element={
            <SignedInOnly>
              <DeleteAccountScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/profile/password"
          element={
            <SignedInOnly>
              <PasswordScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/profile/phone"
          element={
            <SignedInOnly>
              <PhoneScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/profile/verify"
          element={
            <SignedInOnly>
              <VerifyProfileScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/profile/notifications"
          element={
            <SignedInOnly>
              <NotificationSettingsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/profile/:field"
          element={
            <SignedInOnly>
              <EditProfileScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/home"
          element={
            <SignedInOnly>
              <MyBuildingsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/join"
          element={
            <SignedInOnly>
              <JoinCodeScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/join/request"
          element={
            <SignedInOnly>
              <JoinRequestScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/new"
          element={
            <SignedInOnly>
              <CreateBuildingScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/created"
          element={
            <SignedInOnly>
              <BuildingCreatedScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId"
          element={
            <SignedInOnly>
              <BuildingHomeScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building"
          element={
            <SignedInOnly>
              <BuildingScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/add-unit"
          element={
            <SignedInOnly>
              <AddUnitScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/structure"
          element={
            <SignedInOnly>
              <StructureScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/about"
          element={
            <SignedInOnly>
              <AboutScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/history"
          element={
            <SignedInOnly>
              <ChangeHistoryScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/support"
          element={
            <SignedInOnly>
              <SupportScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/people"
          element={
            <SignedInOnly>
              <PeopleRegisterScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/devices"
          element={
            <SignedInOnly>
              <DevicesScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/register"
          element={
            <SignedInOnly>
              <UnitRegisterScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/units/:unitId"
          element={
            <SignedInOnly>
              <UnitScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/units/:unitId/people"
          element={
            <SignedInOnly>
              <UnitPeopleScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/building/units/:unitId/dossier"
          element={
            <SignedInOnly>
              <DossierScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/documents"
          element={
            <SignedInOnly>
              <DocumentsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/documents/offers"
          element={
            <SignedInOnly>
              <OffersScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/documents/shelf/:shelf"
          element={
            <SignedInOnly>
              <ShelfScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/services"
          element={
            <SignedInOnly>
              <ServicesScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/services/:category/place/:placeId"
          element={
            <SignedInOnly>
              <PlaceScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/services/:category"
          element={
            <SignedInOnly>
              <ServiceCategoryScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/access"
          element={
            <SignedInOnly>
              <UnlockScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/help"
          element={
            <SignedInOnly>
              <HelpScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/manage"
          element={
            <SignedInOnly>
              <ManagementScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/manage/invite"
          element={
            <SignedInOnly>
              <InviteNeighboursScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/manage/requests"
          element={
            <SignedInOnly>
              <JoinRequestsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/manage/delete"
          element={
            <SignedInOnly>
              <DeleteBuildingScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/manage/entrances"
          element={
            <SignedInOnly>
              <EntrancesScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance"
          element={
            <SignedInOnly>
              <FinanceScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/pay"
          element={
            <SignedInOnly>
              <PayScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/unpaid"
          element={
            <SignedInOnly>
              <UnpaidScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/payers"
          element={
            <SignedInOnly>
              <FeePayersScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/history"
          element={
            <SignedInOnly>
              <HistoryScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/reports"
          element={
            <SignedInOnly>
              <ReportsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/rules"
          element={
            <SignedInOnly>
              <FeeRulesScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/rules/general"
          element={
            <SignedInOnly>
              <GeneralRuleScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/rules/edit"
          element={
            <SignedInOnly>
              <FeeRuleEditScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/payments/:paymentId"
          element={
            <SignedInOnly>
              <PaymentReturnScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/cash"
          element={
            <SignedInOnly>
              <CashBookScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/cash/income"
          element={
            <SignedInOnly>
              <CashIncomeScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/cash/expense"
          element={
            <SignedInOnly>
              <CashExpenseScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/cash/receipts/:receiptId"
          element={
            <SignedInOnly>
              <ReceiptScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/finance/expenses/:expenseId"
          element={
            <SignedInOnly>
              <ExpenseScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/manage/controller"
          element={
            <SignedInOnly>
              <ControllerScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community"
          element={
            <SignedInOnly>
              <CommunityScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/contacts"
          element={
            <SignedInOnly>
              <ContactsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/new"
          element={
            <SignedInOnly>
              <NewConversationScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/groups/new"
          element={
            <SignedInOnly>
              <CreateGroupScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/chat/direct/:userId"
          element={
            <SignedInOnly>
              <DirectChatScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/chat/:conversationId"
          element={
            <SignedInOnly>
              <ConversationScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/profile/sharing"
          element={
            <SignedInOnly>
              <SharingScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/signals/new"
          element={
            <SignedInOnly>
              <NewSignalScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/polls/new"
          element={
            <SignedInOnly>
              <NewPollScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/meetings/new"
          element={
            <SignedInOnly>
              <NewMeetingScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/meetings/:meetingId/room"
          element={
            <SignedInOnly>
              <Suspense fallback={<div role="status">…</div>}>
                <MeetingRoomScreen />
              </Suspense>
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/meetings/:meetingId/protocol"
          element={
            <SignedInOnly>
              <ProtocolScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/withdrawals"
          element={
            <SignedInOnly>
              <WithdrawalsScreen />
            </SignedInOnly>
          }
        />
        <Route
          path="/buildings/:buildingId/community/announcements/new"
          element={
            <SignedInOnly>
              <AnnouncementScreen />
            </SignedInOnly>
          }
        />
        {/* A manager invite link works signed in or out (it asks to sign in first). */}
        <Route path="/invite/:token" element={<InviteScreen />} />
        <Route
          path="*"
          element={<Navigate to={auth.status === 'signedIn' ? '/home' : '/login'} replace />}
        />
      </Routes>
    </>
  );
}

function SignedOutOnly({ children }: { children: ReactNode }) {
  const auth = useAuth();
  return auth.status === 'signedIn' ? (
    <Navigate to={peekReturnTo() ?? '/home'} replace />
  ) : (
    children
  );
}

function SignedInOnly({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const location = useLocation();
  const here = location.pathname + location.search;
  const signedIn = auth.status === 'signedIn';

  // Back where a shared link pointed: the remembered address has done its job.
  useEffect(() => {
    if (signedIn && peekReturnTo() === here) clearReturnTo();
  }, [signedIn, here]);

  if (signedIn) return children;
  // A link opened while signed out (e.g. a join link) continues after sign-in.
  if (here !== '/home') rememberReturnTo(here);
  const notice = peekSignOutNotice();
  return <Navigate to="/login" replace state={notice ? { notice } : undefined} />;
}
