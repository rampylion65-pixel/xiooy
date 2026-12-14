import { Link } from "react-router-dom";
export function Footer(){return <footer className="footer"><p>Download only content you own or have permission to download.</p><div><Link to="/privacy">Privacy</Link><Link to="/terms">Terms</Link><Link to="/dmca">DMCA</Link><Link to="/founder">Founder</Link></div><small>© {new Date().getFullYear()} Xiooy</small></footer>}
