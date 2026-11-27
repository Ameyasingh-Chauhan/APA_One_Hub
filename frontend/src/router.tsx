import { lazy, Suspense, type ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { AppShell } from '@/components/shell/AppShell';
import { Spinner } from '@/components/ui';
import Login from '@/pages/auth/Login';
import BrokerDashboard from '@/pages/broker/Dashboard';
import CaseDetail from '@/pages/broker/CaseDetail';
import NewSubmission from '@/pages/broker/NewSubmission';
import Administration from '@/pages/broker/Administration';
import BrokerPayments from '@/pages/broker/Payments';
import BrokerReports from '@/pages/broker/Reports';
import ServiceRequests from '@/pages/broker/ServiceRequests';
import Submissions from '@/pages/broker/Submissions';
import About from '@/pages/common/About';
import NotFound from '@/pages/common/NotFound';
import PoliciesPage from '@/pages/common/PoliciesPage';
import StaffProfile from '@/pages/common/StaffProfile';
import ClaimDetail from '@/pages/claims/ClaimDetail';
import ClaimsList from '@/pages/claims/ClaimsList';
import NewClaim from '@/pages/claims/NewClaim';
import ApplicationDetail from '@/pages/customer/ApplicationDetail';
import Applications from '@/pages/customer/Applications';
import Buy from '@/pages/customer/Buy';
import CustomerClaimDetail from '@/pages/customer/ClaimDetail';
import CustomerClaims from '@/pages/customer/Claims';
import CustomerDocuments from '@/pages/customer/Documents';
import CustomerHome from '@/pages/customer/Home';
import CustomerMessages from '@/pages/customer/Messages';
import CustomerNotifications from '@/pages/customer/Notifications';
import CustomerPolicies from '@/pages/customer/Policies';
import CustomerProfile from '@/pages/customer/Profile';
import CustomerPayments from '@/pages/customer/Payments';
import AuditPage from '@/pages/admin/Audit';
import ControlTower from '@/pages/admin/ControlTower';
import AdminMonitor from '@/pages/admin/Monitor';
import UsersPage from '@/pages/admin/Users';
import UnderwriterDashboard from '@/pages/underwriter/Dashboard';
import UnderwriterMessages from '@/pages/underwriter/Messages';
import UnderwriterReports from '@/pages/underwriter/Reports';
import Settlements from '@/pages/underwriter/Settlements';
import Workbench from '@/pages/underwriter/Workbench';
import { homePathFor, personaOf, useAuth } from '@/store/auth';
import type { Persona } from '@/lib/types';

/** The payment link's deep link (`/customer/pay/DN-…`): open the Payments page with the modal already open. */
function PayDeepLink() {
  const { noteId = '' } = useParams();
  return <Navigate to={`/customer/payments?pay=${encodeURIComponent(noteId)}`} replace />;
}

const KitchenSink = lazy(() => import('@/pages/dev/KitchenSink'));

function FullPageSpinner() {
  return (
    <div className="grid min-h-screen place-items-center bg-bg text-fg-subtle">
      <Spinner size={24} label="Loading" />
    </div>
  );
}

/** Signed-in users only; optionally for a specific persona. Anyone else goes to their own home.
 *  The admin may enter the broker, underwriter and admin areas whichever persona is selected (it holds
 *  those roles); the customer area needs the Customer persona, because it is scoped to one customer. */
function RequireAuth({ role, children }: { role?: Persona; children: ReactNode }) {
  const { user, status, context } = useAuth();
  const location = useLocation();
  if (status !== 'ready') return <FullPageSpinner />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (role) {
    const persona = personaOf(user, context);
    const adminMayEnter = user.primaryRole === 'admin' && role !== 'customer';
    if (persona !== role && !adminMayEnter) return <Navigate to={homePathFor(user)} replace />;
  }
  return <>{children}</>;
}

export function AppRoutes() {
  const { user, status } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      {import.meta.env.DEV && (
        <Route path="/kitchen-sink" element={<Suspense fallback={<FullPageSpinner />}><KitchenSink /></Suspense>} />
      )}

      <Route path="/broker" element={<RequireAuth role="broker"><AppShell /></RequireAuth>}>
        <Route index element={<BrokerDashboard />} />
        <Route path="new-submission" element={<NewSubmission />} />
        <Route path="submissions" element={<Submissions />} />
        <Route path="submissions/:id" element={<CaseDetail />} />
        <Route path="policies" element={<PoliciesPage mode="broker" />} />
        <Route path="claims" element={<ClaimsList mode="broker" />} />
        <Route path="claims/new" element={<NewClaim mode="broker" />} />
        <Route path="claims/:id" element={<ClaimDetail mode="broker" />} />
        <Route path="payments" element={<BrokerPayments />} />
        <Route path="reports" element={<BrokerReports />} />
        <Route path="documents" element={<Navigate to="/broker/reports?tab=documents" replace />} />
        <Route path="service-requests/*" element={<ServiceRequests />} />
        <Route path="admin" element={<Administration />} />
        <Route path="profile" element={<StaffProfile />} />
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route path="/underwriter" element={<RequireAuth role="underwriter"><AppShell /></RequireAuth>}>
        <Route index element={<UnderwriterDashboard />} />
        <Route path="underwriting" element={<Workbench />} />
        <Route path="cases/:id" element={<Workbench />} />
        <Route path="policies" element={<PoliciesPage mode="underwriter" />} />
        <Route path="claims" element={<ClaimsList mode="underwriter" />} />
        <Route path="claims/:id" element={<ClaimDetail mode="underwriter" />} />
        <Route path="settlements" element={<Settlements />} />
        <Route path="reports" element={<UnderwriterReports />} />
        <Route path="messages" element={<UnderwriterMessages />} />
        <Route path="profile" element={<StaffProfile />} />
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route path="/admin" element={<RequireAuth role="admin"><AppShell /></RequireAuth>}>
        <Route index element={<ControlTower />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="monitor" element={<AdminMonitor />} />
        <Route path="profile" element={<StaffProfile />} />
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route path="/customer" element={<RequireAuth role="customer"><AppShell /></RequireAuth>}>
        <Route index element={<CustomerHome />} />
        <Route path="buy" element={<Buy />} />
        <Route path="applications" element={<Applications />} />
        <Route path="applications/:id" element={<ApplicationDetail />} />
        <Route path="policies" element={<CustomerPolicies />} />
        <Route path="claims" element={<CustomerClaims />} />
        <Route path="claims/new" element={<NewClaim mode="customer" />} />
        <Route path="claims/:id" element={<CustomerClaimDetail />} />
        <Route path="payments" element={<CustomerPayments />} />
        <Route path="pay/:noteId" element={<PayDeepLink />} />
        <Route path="messages" element={<CustomerMessages />} />
        <Route path="notifications" element={<CustomerNotifications />} />
        <Route path="documents" element={<CustomerDocuments />} />
        <Route path="profile" element={<CustomerProfile />} />
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route path="/about" element={<RequireAuth><AppShell /></RequireAuth>}>
        <Route index element={<About />} />
      </Route>

      <Route path="/" element={status !== 'ready' ? <FullPageSpinner /> : <Navigate to={user ? homePathFor(user) : '/login'} replace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
