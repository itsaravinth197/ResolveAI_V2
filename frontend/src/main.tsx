import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "reactflow/dist/style.css";
import "./index.css";
import Layout from "./Layout";
import { AuthProvider, RequireAuth } from "./auth";
import { ToastProvider } from "./toast";
import { applyTheme, currentTheme } from "./theme";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Cases from "./pages/Cases";
import NewDispute from "./pages/NewDispute";
import Workspace from "./pages/Workspace";
import WhatIf from "./pages/WhatIf";
import Audit from "./pages/Audit";
import Report from "./pages/Report";
import Integrations from "./pages/Integrations";
import UsersPage from "./pages/Users";
import Profile from "./pages/Profile";

applyTheme(currentTheme());

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <ToastProvider>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Login mode="register" />} />
            <Route element={<RequireAuth><Layout /></RequireAuth>}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/cases" element={<Cases />} />
              <Route path="/new" element={<RequireAuth perm="case:create"><NewDispute /></RequireAuth>} />
              <Route path="/cases/:id/edit" element={<RequireAuth perm="case:edit"><NewDispute /></RequireAuth>} />
              <Route path="/cases/:id" element={<Workspace />} />
              <Route path="/cases/:id/whatif" element={<WhatIf />} />
              <Route path="/cases/:id/audit" element={<Audit />} />
              <Route path="/cases/:id/report" element={<Report />} />
              <Route path="/integrations" element={<RequireAuth perm="integrations:read"><Integrations /></RequireAuth>} />
              <Route path="/users" element={<RequireAuth perm="users:manage"><UsersPage /></RequireAuth>} />
              <Route path="/profile" element={<Profile />} />
              <Route path="*" element={<div className="py-20 text-center text-slate-500">Page not found.</div>} />
            </Route>
          </Routes>
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);
