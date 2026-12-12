import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.tsx';
import AdminPage from './pages/AdminPage';
import LoginPage from './pages/LoginPage';
import './index.css';
import './admin.css';

const path = window.location.pathname;
const Page = path === '/admin' ? AdminPage : path === '/login' ? LoginPage : App;

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Page />
  </StrictMode>
);