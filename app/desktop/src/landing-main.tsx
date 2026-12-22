import ReactDOM from "react-dom/client";
import "./index.css";
import "./landing.css";
import { LandingPage } from "./landing-page";

document.documentElement.classList.add("dark");

ReactDOM.createRoot(document.getElementById("root")!).render(<LandingPage />);
