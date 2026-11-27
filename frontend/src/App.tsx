import { useEffect } from 'react';
import { BrowserRouter, useNavigate } from 'react-router-dom';
import { MotionConfig } from 'motion/react';
import { Toaster } from '@/components/ui';
import { AppRoutes } from '@/router';
import { useAuth } from '@/store/auth';
import { ThemeProvider } from '@/theme/ThemeProvider';

/** Restores the session once, and sends the user to login if it expires mid-session. */
function SessionGate() {
  const restore = useAuth((s) => s.restore);
  const sessionExpired = useAuth((s) => s.sessionExpired);
  const navigate = useNavigate();

  useEffect(() => {
    void restore();
  }, [restore]);

  useEffect(() => {
    if (sessionExpired && window.location.pathname !== '/login') {
      navigate('/login', { replace: true, state: { expired: true } });
    }
  }, [sessionExpired, navigate]);

  return <AppRoutes />;
}

export default function App() {
  return (
    <ThemeProvider>
      {/* Motion respects prefers-reduced-motion everywhere (transforms skipped, opacity kept). */}
      <MotionConfig reducedMotion="user">
        <BrowserRouter>
          <SessionGate />
          <Toaster />
        </BrowserRouter>
      </MotionConfig>
    </ThemeProvider>
  );
}
