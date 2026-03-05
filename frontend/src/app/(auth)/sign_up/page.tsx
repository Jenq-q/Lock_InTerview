// "use client";

// import Link from 'next/link';
// import styles from './signup.module.css';
// import { useRouter } from "next/navigation";
// import { useState } from "react";
// import {
//     useCreateUserWithEmailAndPassword,
//     useSendEmailVerification,
// } from "react-firebase-hooks/auth";
// import {auth } from "../../../../backend/firebase";

// export default function SignUp() {
//   const router=useRouter();
//     const [createUser] = useCreateUserWithEmailAndPassword(auth);
//     const [sendEmailVerification]= useSendEmailVerification(auth);

//     const [email, setEmail]=useState("");
//     const [password, setPassword]=useState("");
//     const[error,setError]=useState("");

//     const onSubmit = async ()=>{
//         await createUser(email,password);
//         await sendEmailVerification();
//         const validationError = validateForm();
//           if (validationError) {
//             setError(validationError);
//           return;
//           }
//         setError("");
//         router.push("/dashboard"); 
//     }

//   const validateForm = () => {
//     const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
//     if (!emailRegex.test(email)) {
//       return "Enter a valid email address";
//     }

//     if (password.length <= 8) {
//       return "Password must be more than 8 characters";
//     }

//     return "";
//   };

//   return (
//     <div className={styles.signin}>
//       <div className={styles.bar}>
//         <h1 className={styles.barText}>Hello There!</h1>
//         <div className={styles.return}>
//           <Link href="/">Back</Link>
//         </div>
//       </div>
//     <div className={styles.signBox}>
//           <div className="signInheader">
//             <h1>SIGN-UP</h1>
//             <span>Sign up to create your account!</span>
//     </div>

//           <div className={styles.inputBox}>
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
        
//         <button className={styles.btn_signin}
//             onClick={onSubmit}>
//                 Sign Up
//             </button> 
//         <div className={styles.footerText}>
//           Already have an account? <a href="/sign_in">Sign-in</a>
//         </div>
//         <div className="errorMsg">
//                   {error && <p className={styles.error}>{error}</p>}
//         </div>
        
//       </div>
//     </div>
//   );
// }

"use client";

import Link from 'next/link';
import styles from './signup.module.css';
import { useRouter } from "next/navigation";
import { useState } from "react";
import { createClient } from "../../../lib/supabse/client"; 

export default function SignUp() {
  const router = useRouter();
  const supabase = createClient();

  const [email, setEmail] = useState("");
  const [username, setUsername]= useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const validateForm = () => {
    if (!username.trim()) {
      return "Username is required";
    }
    if (username.length < 3) {
      return "Username must be at least 3 characters";
    }
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(email)) {
      return "Enter a valid email address";
    }
    if (password.length <= 8) {
      return "Password must be more than 8 characters";
    }
    return "";
  };

  const onSubmit = async () => {
    // Validate first before making any request
    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setError("");
    setLoading(true);

    try {
      const { data, error: signUpError } = await supabase.auth.signUp({
  email,
  password,
  options: {
    data: {
      username,
      full_name: username,
    },
  },
});

if (signUpError) {
  setError(signUpError.message);
  return;
}

if (!data.user) {
  setError("Signup failed. Please try again.");
  return;
}

// Now TypeScript knows data.user is NOT null below this line
const { error: profileError } = await supabase
  .from("profiles")
  .insert({
    id: data.user.id,
    username: username,
  });

if (profileError) {
  setError(profileError.message);
  return;
}
 if (data.user) {
        router.push("/dashboard");
      }

    } 
    catch (err) {
      setError("Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={styles.signin}>
      <div className={styles.bar}>
        <h1 className={styles.barText}>Hello There!</h1>
        <div className={styles.return}>
          <Link href="/">Back</Link>
        </div>
      </div>
      <div className={styles.signBox}>
        <div className="signInheader">
          <h1>SIGN-UP</h1>
          <span>Sign up to create your account!</span>
        </div>
        <div className={styles.inputBox}>
          <input
            type="text"
            onChange={(e) => setUsername(e.target.value)}
            value={username}
            placeholder='username'
            className={styles.inputField}
          />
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

        <button
          className={styles.btn_signin}
          onClick={onSubmit}
          disabled={loading}
        >
          {loading ? "Signing up..." : "Sign Up"}
        </button>

        <div className={styles.footerText}>
          Already have an account? <a href="/sign_in">Sign-in</a>
        </div>
        <div className="errorMsg">
          {error && <p className={styles.error}>{error}</p>}
        </div>
      </div>
    </div>
  );
}