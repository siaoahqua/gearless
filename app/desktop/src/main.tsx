import ReactDOM from "react-dom/client";
import App from "./App";
import { ThemeProvider } from "@/components/theme-provider";
import "./index.css";

if (localStorage.getItem("theme") === "system") {
  localStorage.setItem("theme", "dark");
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <ThemeProvider
    attribute="class"
    defaultTheme="dark"
    storageKey="theme"
    disableTransitionOnChange
  >
    <App />
  </ThemeProvider>,
);
