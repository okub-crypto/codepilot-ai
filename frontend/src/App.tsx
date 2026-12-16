import { Suspense, lazy } from "react";
import { Route, Routes } from "react-router-dom";

import ProtectedRoute from "./components/ProtectedRoute";
import { AuthProvider } from "./context/AuthContext";

// Routes are split so the syntax highlighter and chat UI only load when the
// user opens a page that needs them; the landing page stays small.
const AIPage = lazy(() => import("./pages/AI/AIPage"));
const BillingPage = lazy(() => import("./pages/Billing/BillingPage"));
const DashboardPage = lazy(() => import("./pages/Dashboard/DashboardPage"));
const ForgotPasswordPage = lazy(() => import("./pages/ForgotPassword/ForgotPasswordPage"));
const HomePage = lazy(() => import("./pages/Home/HomePage"));
const LoginPage = lazy(() => import("./pages/Login/LoginPage"));
const NotFoundPage = lazy(() => import("./pages/NotFound/NotFoundPage"));
const ProjectDetailPage = lazy(() => import("./pages/Projects/ProjectDetailPage"));
const ProjectsPage = lazy(() => import("./pages/Projects/ProjectsPage"));
const RegisterPage = lazy(() => import("./pages/Register/RegisterPage"));
const ResetPasswordPage = lazy(() => import("./pages/ResetPassword/ResetPasswordPage"));
const VerifyEmailPage = lazy(() => import("./pages/VerifyEmail/VerifyEmailPage"));

function RouteFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950">
      <p role="status" className="text-sm text-slate-400">
        Loading…
      </p>
    </div>
  );
}

function App() {
  return (
    <AuthProvider>
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          {/* Public */}
          <Route path="/" element={<HomePage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />

          {/* Authenticated */}
          <Route element={<ProtectedRoute />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
            <Route path="/ai" element={<AIPage />} />
            <Route path="/billing" element={<BillingPage />} />
          </Route>

          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>
    </AuthProvider>
  );
}

export default App;
