import { NavLink } from "react-router-dom";
import { AudioWaveform } from "lucide-react";
export function Nav(){return <header className="nav"><div className="nav-inner"><NavLink to="/" className="brand"><AudioWaveform size={23}/><span>Xiooy</span></NavLink><nav><NavLink to="/" end>Single</NavLink><NavLink to="/?mode=playlist">Playlist</NavLink></nav></div></header>}
