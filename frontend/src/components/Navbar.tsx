import { Sparkles } from "lucide-react";

export default function Navbar() {
  return (
    <header className="navbar">
      <a className="brand" href="/">
        <span className="brand-icon"><Sparkles size={19} /></span>
        <span>DesiMeme <b>AI</b></span>
      </a>
      <span className="nav-note">Made for your group chats 🇮🇳</span>
    </header>
  );
}
