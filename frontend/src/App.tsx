import { useAuthStore } from "./store/useAuthStore";
import { LoginPage } from "./pages/LoginPage";
import { WorkspacePage } from "./pages/WorkspacePage";

export function App() {
  const user = useAuthStore((s) => s.user);
  return user ? <WorkspacePage /> : <LoginPage />;
}
export default App;
