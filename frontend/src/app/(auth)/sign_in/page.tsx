// "use client";

// import Link from 'next/link';
// import styles from './signin.module.css';
// import { useRouter } from "next/navigation";
// import { useState } from "react";
// import {useSignInWithEmailAndPassword} from "react-firebase-hooks/auth";
// import {auth } from "../../../../backend/firebase";

// export default function SignIn() {
//   const router = useRouter();
//   const [signInUserWithEmailAndPAssword]=useSignInWithEmailAndPassword(auth);

//   const [email, setEmail]=useState("");
//   const [password, setPassword]=useState("");
//   const[error,setError]=useState("");

//   const onSubmit = async ()=>{
//         const validationError = validateForm();
//           if (validationError) {
//             setError(validationError);
//           return;
//           }
//         setError("");
//         const response= await signInUserWithEmailAndPAssword(email,password);
//         if(response){
//           router.push("/dashboard");
//         }
//         else {
//           setError("Invalid email or password");
//         }
        
//     }

//   const validateForm = () => {
//     if (!email.trim()) {
//       return "email is required";
//     }

//     const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
//     if (!emailRegex.test(email)) {
//       return "Enter a valid email address";
//     }

//     if (!password) {
//       return "Password is required";
//     }

//     if (password.length <= 8) {
//       return "Password must be more than 8 characters";
//     }

//     return "";
//   };

//   return (
//     <div className={styles.signin}>
//         <div className={styles.bar}>
//             <h1 className={styles.barText}>Welcome Back!</h1>
//             <div className={styles.return}>
//                 <Link href="/">Back</Link>
//             </div>
//         </div>

//         <div className={styles.signBox}>
//           <div className="signInheader">
//             <h1>SIGN-IN</h1>
//             <span>Please sign-in to start practicing!</span>
//           </div>
//         <div className={styles.inputBox}>
//             <input 
//               type="text"
//               onChange={(e)=> setEmail(e.target.value)}
//               value={email}
//               placeholder='email'
//               className={styles.inputField}/>

//             <input 
//               type="password"
//               onChange={(e)=> setPassword(e.target.value)}
//               value={password}
//               placeholder='password'
//               className={styles.inputField}/>  
//         </div>
        
//         <div className={styles.options}>
//           <label>
//             <input type="checkbox" />
//             <span>Remember me</span>
//           </label>
//           <a href="#">Forgot Password?</a>
//         </div>
//         <button className={styles.btn_signin}
//             onClick={onSubmit}>
//                 Sign In
//         </button> 
//         <div className={styles.footerText}>
//           Don’t have an account? <a href="/sign_up">Sign-up</a>
//         </div>
//          <div className="errorMsg">
//                   {error && <p className={styles.error}>{error}</p>}
//         </div>
//       </div>
//     </div>
//   );
// }
// // "use client";

// // import Link from "next/link";
// // import styles from "./signin.module.css";
// // import { useRouter } from "next/navigation";
// // import { useState } from "react";
// // import { useSignInWithEmailAndPassword } from "react-firebase-hooks/auth";
// // import { auth } from "../../../../backend/firebase";

// // export default function SignIn() {
// //   const router = useRouter();

// //   const [signInWithEmailAndPassword, user, loading, firebaseError] =
// //     useSignInWithEmailAndPassword(auth);

// //   const [email, setEmail] = useState("");
// //   const [password, setPassword] = useState("");
// //   const [error, setError] = useState("");

// //   const validateForm = () => {
// //     if (!email.trim()) return "email is required";

// //     const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
// //     if (!emailRegex.test(email)) return "Enter a valid email address";

// //     if (!password) return "Password is required";

// //     if (password.length <= 8) return "Password must be more than 8 characters";

// //     return "";
// //   };

// //   const onSubmit = async () => {
// //     const validationError = validateForm();
// //     if (validationError) {
// //       setError(validationError);
// //       return;
// //     }

// //     setError("");

// //     try {
// //       const res = await signInWithEmailAndPassword(email, password);

// //       if (res) {
// //         router.push("/dashboard");
// //       }
// //     } catch (e) {
// //       console.log(e);
// //     }
// //   };

// //   return (
// //     <div className={styles.signin}>
// //       <div className={styles.bar}>
// //         <h1 className={styles.barText}>Welcome Back!</h1>
// //         <div className={styles.return}>
// //           <Link href="/">Back</Link>
// //         </div>
// //       </div>

// //       <div className={styles.signBox}>
// //         <input
// //           type="text"
// //           onChange={(e) => setEmail(e.target.value)}
// //           value={email}
// //           placeholder="email"
// //           className="text-xl px-4 py-2 rounded-md border border-gray-300 mb-4"
// //         />

// //         <input
// //           type="password"
// //           onChange={(e) => setPassword(e.target.value)}
// //           value={password}
// //           placeholder="password"
// //           className="signIn"
// //         />

// //         <div className={styles.options}>
// //           <label>
// //             <input type="checkbox" />
// //             <span>Remember me</span>
// //           </label>
// //           <a href="#">Forgot Password?</a>
// //         </div>

// //         <button className="btn-signin" onClick={onSubmit} disabled={loading}>
// //           {loading ? "Signing in..." : "Sign In"}
// //         </button>

// //         <div className={styles.footerText}>
// //           Don’t have an account? <a href="/sign_up">Sign-up</a>
// //         </div>

// //         <div className="errorMsg">
// //           {(error || firebaseError) && (
// //             <p className={styles.error}>{error || firebaseError?.message}</p>
// //           )}
// //         </div>
// //       </div>
// //     </div>
// //   );
// // }
"use client";

import Link from 'next/link';
import styles from './signin.module.css';
import { useRouter } from "next/navigation";
import { useState } from "react";
import { createClient } from "../../../lib/supabse/client";

export default function SignIn() {
  const router = useRouter();
  const supabase = createClient();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const validateForm = () => {
    if (!email.trim()) {
      return "Email is required";
    }
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(email)) {
      return "Enter a valid email address";
    }
    if (!password) {
      return "Password is required";
    }
    if (password.length <= 8) {
      return "Password must be more than 8 characters";
    }
    return "";
  };

  const onSubmit = async () => {
    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError("");
    setLoading(true);

    try {
      const { data, error: signInError } = await supabase.auth.signInWithPassword({
        email,
        password,
      });

      if (signInError) {
        setError("Invalid email or password");
        return;
      }

      if (data.user) {
        router.push("/dashboard");
      }

    } catch (err) {
      setError("Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={styles.signin}>
      <div className={styles.bar}>
        <h1 className={styles.barText}>Welcome Back!</h1>
        <div className={styles.return}>
          <Link href="/">Back</Link>
        </div>
      </div>

      <div className={styles.signBox}>
        <div className="signInheader">
          <h1>SIGN-IN</h1>
          <span>Please sign-in to start practicing!</span>
        </div>
        <div className={styles.inputBox}>
          <input
            type="text"
            onChange={(e) => setEmail(e.target.value)}
            value={email}
            placeholder='email'
            className={styles.inputField}
          />
          <input
            type="password"
            onChange={(e) => setPassword(e.target.value)}
            value={password}
            placeholder='password'
            className={styles.inputField}
          />
        </div>

        <div className={styles.options}>
          <label>
            <input type="checkbox" />
            <span>Remember me</span>
          </label>
          <a href="#">Forgot Password?</a>
        </div>

        <button
          className={styles.btn_signin}
          onClick={onSubmit}
          disabled={loading}
        >
          {loading ? "Signing in..." : "Sign In"}
        </button>

        <div className={styles.footerText}>
          Don't have an account? <a href="/sign_up">Sign-up</a>
        </div>
        <div className="errorMsg">
          {error && <p className={styles.error}>{error}</p>}
        </div>
      </div>
    </div>
  );
}