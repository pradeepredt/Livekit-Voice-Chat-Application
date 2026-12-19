import { useState, useEffect, lazy, Suspense } from "react";
import { Navigate, Routes, Route, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, client } from "./services/api";
import { observe, logout } from "./services/firebase";
import { LoginPage } from "./pages/LoginPage";
import { Spin } from "./components/ui/common";
import { Button } from "./components/ui/button";
import type { Profile } from "./types";
import { Dashboard, Shell } from "./pages/DashboardPage";
import { History, Details } from "./pages/HistoryPage";
const PreJoin = lazy(() => import("./pages/PreJoinPage"));
const Admin = lazy(() => import("./pages/AdminPage"));
export default function App() {
  const [uid, setUid] = useState<string | null>(),
    loc = useLocation();
  useEffect(
    () =>
      observe((user) => {
        if (!user) client.clear();
        setUid(user?.uid || null);
      }),
    [],
  );
  const profile = useQuery({
    queryKey: ["me", uid],
    queryFn: () => api<Profile>("/users/sync", {}),
    enabled: !!uid,
    staleTime: Infinity,
  });
  if (uid === undefined)
    return (
      <div className="center">
        <Spin />
      </div>
    );
  if (!uid && loc.pathname.startsWith("/join/"))
    sessionStorage.setItem("invite", loc.pathname);
  if (!uid || new URLSearchParams(loc.search).has("oobCode"))
    return <LoginPage key={loc.pathname + loc.search} />;
  const invite = sessionStorage.getItem("invite");
  if (invite) {
    sessionStorage.removeItem("invite");
    if (loc.pathname !== invite && /^\/join\/[a-z0-9-]+$/.test(invite))
      return <Navigate replace to={invite} />;
  }
  if (profile.error)
    return (
      <div className="center gap-4">
        <p>{profile.error.message}</p>
        <Button onClick={() => profile.refetch()}>Retry</Button>
        <Button variant="ghost" onClick={logout}>
          Sign out
        </Button>
      </div>
    );
  const u = profile.data;
  if (!u)
    return (
      <div className="center">
        <Spin />
      </div>
    );
  return (
    <Suspense
      fallback={
        <div className="center">
          <Spin />
        </div>
      }
    >
      <Routes>
        <Route element={<Shell user={u} />}>
          <Route path="/" element={<Dashboard user={u} />} />
          <Route path="/history" element={<History />} />
          {u.isAdmin && (
            <Route
              path="/admin"
              element={<Admin key={u.firebaseUid} actor={u.firebaseUid} />}
            />
          )}
          <Route path="/history/:id" element={<Details />} />
        </Route>
        <Route path="/join/:code" element={<PreJoin user={u} />} />
        <Route path="*" element={<Navigate replace to="/" />} />
      </Routes>
    </Suspense>
  );
}
