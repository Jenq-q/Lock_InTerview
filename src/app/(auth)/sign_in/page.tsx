// "use client";

// import Link from 'next/link';
// import LoginSignup from '@/components/LoginSignup';
// import Button from '@/components/Button';
// import styles from './signin.module.css';
// import { useRouter } from "next/navigation";


// export default function SignIn() {
//     const router = useRouter();
//   return (
//     <div className={styles.signin}>
//       <div className={styles.bar}>
//         <h1 className={styles.barText}>
//           Welcome Back!
//         </h1>
//         <div className={styles.return}>
//           <Link href="/">Back</Link>
//         </div>
//       </div>
//       <div className={styles.signBox}>
//           <div className={styles.container}>
//             <h1>Sign In</h1>
//             <span>Welcome back. Please sign-in to your account</span><br/>
//             <h3>Username</h3>
//             <LoginSignup typeName={"text"}/>
//             <h3>Password</h3>
//             <LoginSignup typeName={"password"}/>
//           </div>
//           <div className={styles.options}>
//             <label>
//               <input type="checkbox" />
//               <span>Remember me</span>
//             </label>
//             <a href="#">Forgot Password?</a>
//           </div> 
//           <div className={styles.btn}>
//             <Link href="/dashboard">
//                 <Button onClick={() => router.push("/dashboard")} btn_name={"Sign In"}/>
//             </Link>
//           </div>
//           <div className={styles.footerText}>
//             Don’t have an account? <a href="/sign_up">Sign-up</a>
//           </div>
//       </div>
//     </div>
//   );
// }
"use client";

import Link from 'next/link';
import LoginSignup from '@/components/LoginSignup';
import Button from '@/components/Button';
import styles from './signin.module.css';
import { useRouter } from "next/navigation";
import { useState } from "react";

export default function SignIn() {
  const router = useRouter();

  const [form, setForm] = useState({
    username: "",
    password: ""
  });

  const [error, setError] = useState("");

  const handleChange = (key: string, value: string) => {
    setForm({ ...form, [key]: value });
  };

  const validateForm = () => {
    if (!form.username.trim()) {
      return "Username is required";
    }

    if (form.username.length < 8) {
      return "Username must be at least 8 characters";
    }

    if (!form.password) {
      return "Password is required";
    }

    if (form.password.length <= 8) {
      return "Password must be more than 8 characters";
    }

    return "";
  };

  const handleSubmit = () => {
    const validationError = validateForm();

    if (validationError) {
      setError(validationError);
      return;
    }

    setError("");
    router.push("/dashboard");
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
        <div className={styles.container}>
          <h1>Sign In</h1>
          <span>Welcome back. Please sign-in to your account</span><br/>

          <h3>Username</h3>
          <LoginSignup
            typeName="text"
            value={form.username}
            onChange={(e: any) =>
              handleChange("username", e.target.value)
            }
          />

          <h3>Password</h3>
          <LoginSignup
            typeName="password"
            value={form.password}
            onChange={(e: any) =>
              handleChange("password", e.target.value)
            }
          />
        </div>

        <div className={styles.options}>
          <label>
            <input type="checkbox" />
            <span>Remember me</span>
          </label>
          <a href="#">Forgot Password?</a>
        </div>

        <div className={styles.btn}>
          <Button onClick={handleSubmit} btn_name="Sign In" />
        </div>

        <div className={styles.footerText}>
          Don’t have an account? <a href="/sign_up">Sign-up</a>
        </div>
         <div className="errorMsg">
                  {error && <p className={styles.error}>{error}</p>}
        </div>
      </div>
    </div>
  );
}
