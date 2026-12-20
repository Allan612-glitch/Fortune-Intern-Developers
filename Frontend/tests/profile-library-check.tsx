import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import ProfilePage from "../src/pages/ProfilePage";
import "../src/index.css";
const user: import("../src/App").AppUser = {name:"Sample Student",email:"sample@example.test",school:"University of Ghana",major:"Computing",avatar:"SS",isAdmin:false,verified:true,role:"student"};
createRoot(document.getElementById("root")!).render(<BrowserRouter><ProfilePage user={user} onAccountDeleted={() => {}} /></BrowserRouter>);
