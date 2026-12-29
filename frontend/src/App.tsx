import React, { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { Layout } from './components/common/Layout';

const LoginPage = lazy(() => import('./pages/auth/LoginPage').then((m) => ({ default: m.LoginPage })));
const SignupPage = lazy(() => import('./pages/auth/SignupPage').then((m) => ({ default: m.SignupPage })));
const CustomerDashboard = lazy(() => import('./pages/customer/CustomerDashboard').then((m) => ({ default: m.CustomerDashboard })));
const NewShipmentPage = lazy(() => import('./pages/customer/NewShipmentPage').then((m) => ({ default: m.NewShipmentPage })));
const RouteAgentPage = lazy(() => import('./pages/customer/RouteAgentPage').then((m) => ({ default: m.RouteAgentPage })));
const MyShipmentsPage = lazy(() => import('./pages/customer/MyShipmentsPage').then((m) => ({ default: m.MyShipmentsPage })));
const MyQuotationsPage = lazy(() => import('./pages/customer/MyQuotationsPage').then((m) => ({ default: m.MyQuotationsPage })));
const QuotationDetailPage = lazy(() => import('./pages/customer/QuotationDetailPage').then((m) => ({ default: m.QuotationDetailPage })));
const ProfilePage = lazy(() => import('./pages/customer/ProfilePage').then((m) => ({ default: m.ProfilePage })));
const WeatherIntelligencePage = lazy(() => import('./pages/customer/WeatherIntelligencePage').then((m) => ({ default: m.WeatherIntelligencePage })));
const FreightQuoteAssistantPage = lazy(() => import('./pages/customer/FreightQuoteAssistantPage').then((m) => ({ default: m.FreightQuoteAssistantPage })));
const CustomsManagementPage = lazy(() => import('./pages/customer/CustomsManagementPage').then((m) => ({ default: m.CustomsManagementPage })));
const NotificationsPage = lazy(() => import('./pages/customer/NotificationsPage').then((m) => ({ default: m.NotificationsPage })));
const AdminDashboard = lazy(() => import('./pages/admin/AdminDashboard').then((m) => ({ default: m.AdminDashboard })));
const CustomersPage = lazy(() => import('./pages/admin/CustomersPage').then((m) => ({ default: m.CustomersPage })));
const RouteDatasetsPage = lazy(() => import('./pages/admin/RouteDatasetsPage').then((m) => ({ default: m.RouteDatasetsPage })));
const PricingManagementPage = lazy(() => import('./pages/admin/PricingManagementPage').then((m) => ({ default: m.PricingManagementPage })));
const AdminShipmentsPage = lazy(() => import('./pages/admin/AdminShipmentsPage').then((m) => ({ default: m.AdminShipmentsPage })));
const AdminQuotationsPage = lazy(() => import('./pages/admin/AdminQuotationsPage').then((m) => ({ default: m.AdminQuotationsPage })));
const AuditLogsPage = lazy(() => import('./pages/admin/AuditLogsPage').then((m) => ({ default: m.AuditLogsPage })));
const CustomsAdminPage = lazy(() => import('./pages/admin/CustomsAdminPage').then((m) => ({ default: m.CustomsAdminPage })));
const WeatherMonitoringPage = lazy(() => import('./pages/admin/WeatherMonitoringPage').then((m) => ({ default: m.WeatherMonitoringPage })));

// Route Protectors
const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated, isAdmin, loading } = useAuth();
  if (loading) {
    return <div className="min-h-screen flex items-center justify-center text-xs font-mono text-slate-400">Loading Brokerage Session...</div>;
  }
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return isAdmin ? <Navigate to="/admin/dashboard" replace /> : <>{children}</>;
};

const AdminRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated, isAdmin, loading } = useAuth();
  if (loading) {
    return <div className="min-h-screen flex items-center justify-center text-xs font-mono text-slate-400">Loading Brokerage Session...</div>;
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  return isAdmin ? <>{children}</> : <Navigate to="/customer/dashboard" replace />;
};

const RootRedirect: React.FC = () => {
  const { isAuthenticated, isAdmin, loading } = useAuth();
  if (loading) return null;
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return isAdmin ? <Navigate to="/admin/dashboard" replace /> : <Navigate to="/customer/dashboard" replace />;
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Suspense fallback={<div role="status" className="min-h-screen flex items-center justify-center text-xs font-mono text-slate-400">Loading FreightQuote workspace…</div>}>
        <Routes>
          {/* Public Authentication */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/signup" element={<SignupPage />} />

          {/* Customer Portal */}
          <Route
            path="/customer"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/customer/dashboard" replace />} />
            <Route path="dashboard" element={<CustomerDashboard />} />
            <Route path="new-shipment" element={<NewShipmentPage />} />
            <Route path="route-agent" element={<RouteAgentPage />} />
            <Route path="shipments" element={<MyShipmentsPage />} />
            <Route path="quotations" element={<MyQuotationsPage />} />
            <Route path="quotations/:quotationId" element={<QuotationDetailPage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route path="weather" element={<WeatherIntelligencePage />} />
            <Route path="customs" element={<CustomsManagementPage />} />
            <Route path="notifications" element={<NotificationsPage />} />
            <Route path="assistant" element={<FreightQuoteAssistantPage admin />} />
          </Route>

          {/* Admin Operations Portal */}
          <Route
            path="/admin"
            element={
              <AdminRoute>
                <Layout />
              </AdminRoute>
            }
          >
            <Route index element={<Navigate to="/admin/dashboard" replace />} />
            <Route path="dashboard" element={<AdminDashboard />} />
            <Route path="customers" element={<CustomersPage />} />
            <Route path="datasets" element={<RouteDatasetsPage />} />
            <Route path="pricing" element={<PricingManagementPage />} />
            <Route path="shipments" element={<AdminShipmentsPage />} />
            <Route path="quotations" element={<AdminQuotationsPage />} />
            <Route path="audit-logs" element={<AuditLogsPage />} />
            <Route path="customs" element={<CustomsAdminPage />} />
            <Route path="customs/documents" element={<CustomsAdminPage />} />
            <Route path="customs/hs-codes" element={<CustomsAdminPage />} />
            <Route path="customs/rules" element={<CustomsAdminPage />} />
            <Route path="weather" element={<WeatherMonitoringPage />} />
            <Route path="notifications" element={<NotificationsPage />} />
            <Route path="assistant" element={<FreightQuoteAssistantPage />} />
          </Route>

          {/* Root & Fallback */}
          <Route path="/" element={<RootRedirect />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </AuthProvider>
    </BrowserRouter>
  );
};

export default App;
