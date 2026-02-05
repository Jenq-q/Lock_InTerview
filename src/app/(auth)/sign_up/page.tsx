// "use client";

// import Link from 'next/link';
// import LoginSignup from '@/components/LoginSignup';
// import Button from '@/components/Button';
// import styles from './signup.module.css';
// import { useRouter } from "next/navigation";

// export default function SignUp() {
//     const router = useRouter();
//   return (
//     <div className={styles.signin}>
//       <div className={styles.bar}>
//         <h1 className={styles.barText}>
//           Hello There!
//         </h1>
//         <div className={styles.return}>
//           <Link href="/">Back</Link>
//         </div>
//       </div>
//       <div className={styles.signBox}>
//             <div className={styles.container}>
//               <h1>Sign Up</h1>
//               <span>Welcome back. Please sign-in to your account</span>
//               <h3>Full Name</h3>
//               <LoginSignup typeName={"text"}/>
//               <h3>Email</h3>
//               <LoginSignup typeName={"email"}/>
//               <h3>Username</h3>
//               <LoginSignup typeName={"text"}/>
//               <h3>Password</h3>
//               <LoginSignup typeName={"password"}/>
//             </div>
//             <div className={styles.btn}>
//             <Link href="/dashboard">
//                 <Button onclick={() => router.push("/dashboard")} btn_name={"Sign Up"}/>
//             </Link>
//         </div>
//         <div className={styles.footerText}>
//           Already have an account? <a href="/sign_in">Sign-in</a>
//         </div>
//         </div>
//         {/* <div className={styles.options}>
//           <label>
//             <input type="checkbox" />
//             <span>Remember me</span>
//           </label>
//           <a href="#">Forgot Password?</a>
//         </div> */}
//       </div>
//   );
// }

"use client";

import Link from 'next/link';
import LoginSignup from '@/components/LoginSignup';
import Button from '@/components/Button';
import styles from './signup.module.css';
import { useRouter } from "next/navigation";
import { useState } from "react";

export default function SignUp() {
  const router = useRouter();

  const [form, setForm] = useState({
    name: "",
    email: "",
    username: "",
    password: ""
  });

  const [error, setError] = useState("");

  const handleChange = (key: string, value: string) => {
    setForm({ ...form, [key]: value });
  };

  const validateForm = () => {
    // Name
    if (!form.name.trim()) {
      return "Name cannot be empty";
    }

    // Email
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(form.email)) {
      return "Enter a valid email address";
    }

    // Username (min 8 chars, only . and _ allowed)
    const usernameRegex = /^[a-zA-Z0-9._]{8,}$/;
    if (!usernameRegex.test(form.username)) {
      return "Username must be at least 8 characters and only use . or _";
    }

    // Password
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
        <h1 className={styles.barText}>Hello There!</h1>
        <div className={styles.return}>
          <Link href="/">Back</Link>
        </div>
      </div>

      <div className={styles.signBox}>
        <div className={styles.container}>
          <h1>Sign Up</h1>
          <span>Welcome back. Please sign-in to your account</span>

          <h3>Full Name</h3>
          <LoginSignup
            typeName="text"
            value={form.name}
            onChange={(e: any) => handleChange("name", e.target.value)}
          />

          <h3>Email</h3>
          <LoginSignup
            typeName="email"
            value={form.email}
            onChange={(e: any) => handleChange("email", e.target.value)}
          />

          <h3>Username</h3>
          <LoginSignup
            typeName="text"
            value={form.username}
            onChange={(e: any) => handleChange("username", e.target.value)}
          />

          <h3>Password</h3>
          <LoginSignup
            typeName="password"
            value={form.password}
            onChange={(e: any) => handleChange("password", e.target.value)}
          />

        </div>

        <div className={styles.btn}>
          <Button onClick={handleSubmit} btn_name="Sign Up" />
        </div>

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
