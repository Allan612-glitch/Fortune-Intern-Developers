import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import ApplicationsPage from "../src/pages/ApplicationsPage";
import StudentPlacementsPage from "../src/pages/StudentPlacementsPage";
import "../src/index.css";
createRoot(document.getElementById("root")!).render(<BrowserRouter>{location.search.includes("placements") ? <StudentPlacementsPage /> : <ApplicationsPage />}</BrowserRouter>);
