import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import UploadPage from "./pages/Upload";
import Transcripts from "./pages/Transcripts";
import Ask from "./pages/Ask";
import SummaryPage from "./pages/Summary";
import QuizPage from "./pages/Quiz";
import Reports from "./pages/Reports";
import Evaluation from "./pages/Evaluation";
import SettingsPage from "./pages/Settings";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="upload" element={<UploadPage />} />
        <Route path="transcripts" element={<Transcripts />} />
        <Route path="transcripts/:id" element={<Transcripts />} />
        <Route path="ask" element={<Ask />} />
        <Route path="summary" element={<SummaryPage />} />
        <Route path="quiz" element={<QuizPage />} />
        <Route path="reports" element={<Reports />} />
        <Route path="evaluation" element={<Evaluation />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<div className="card">Page not found.</div>} />
      </Route>
    </Routes>
  );
}
