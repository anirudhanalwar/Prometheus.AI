import { useState } from "react";
import { signInWithPopup } from "firebase/auth";
import { auth, provider } from "../firebase";
import "./login.css";
import logo from "../assets/logo.png";
import stadium from "../assets/stadium.png";

function Login(){
    const[email,setEmail]=useState("");
    const handleGoogleLogin = async () => {
        try {
            const result = await signInWithPopup(auth, provider);
            const user = result.user;
            console.log("Google login success:", user.displayName, user.email);
            // TODO: redirect to dashboard after successful login
        } catch (error) {
            console.error("Google login error:", error);
            alert("Google sign-in failed. Please try again.");
        }
    };
    const handleEmailLogin =()=>{
        console.log("Email login",email);
    };
    const handleLearnMore=()=>{
        console.log("you clicked learn more")
    }

    return(
        <main className="login-page">

            {/* ── LEFT PANEL ── */}
            <div className="login-left">
                <div className="login-content">

                    {/* Logo — icon + brand name */}
                    <div className="login-logo">
                        <img src={logo} alt="Promotheus AI" className="logo-img" />
                        
                    </div>

                    <h1 className="login-heading">
                        hit the six<br/>
                        or take the wicket
                    </h1>
                    <div className="login-card">
                        <p className="login-description">prometheus is not here to win you matches but to win you tournaments.</p>
                        <button className="google-button" onClick={handleGoogleLogin}>
                            {/* Official Google G SVG */}
                            <svg className="google-g-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="22" height="22">
                                <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
                                <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
                                <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
                                <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
                                <path fill="none" d="M0 0h48v48H0z"/>
                            </svg>
                            <span className="google-btn-text">Continue with Google</span>
                        </button>
                        <div className="login-divider">OR</div>
                        <input className="email-input" type="email" placeholder="yourcoachingrole@gmail.com" value={email} onChange={(event)=>setEmail(event.target.value)}/>
                    </div>
                    <button
                        className="email-button"
                        onClick={handleEmailLogin}
                    >
                        Continue with email
                    </button>
                    <button
                        className="learn-more-button"
                        onClick={handleLearnMore}
                    >
                        Learn more ↓
                    </button>
                </div>
            </div>

            {/* ── RIGHT PANEL ── */}
            <div className="login-right">
                <img
                    src={stadium}
                    alt="Cricket stadium crowd"
                    className="stadium-image"
                />
                <div className="stadium-overlay" />
            </div>

        </main>
    )
}

export default Login;