import { initializeApp } from "firebase/app";
import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  sendPasswordResetEmail,
  sendEmailVerification,
  signOut,
  onAuthStateChanged,
  confirmPasswordReset,
  applyActionCode,
  type User,
} from "firebase/auth";
const env = import.meta.env;
const auth =
  env.VITE_FIREBASE_API_KEY && env.VITE_FIREBASE_PROJECT_ID
    ? getAuth(
        initializeApp({
          apiKey: env.VITE_FIREBASE_API_KEY,
          projectId: env.VITE_FIREBASE_PROJECT_ID,
          authDomain: env.VITE_FIREBASE_AUTH_DOMAIN,
          appId: env.VITE_FIREBASE_APP_ID,
          storageBucket: env.VITE_FIREBASE_STORAGE_BUCKET,
          messagingSenderId: env.VITE_FIREBASE_MESSAGING_SENDER_ID,
        }),
      )
    : null;
function configured() {
  if (!auth)
    throw Error(
      "Set your Firebase web configuration in frontend/.env to sign in.",
    );
  return auth;
}
export const observe = (cb: (user: User | null) => void) => {
  if (!auth) {
    cb(null);
    return;
  }
  return onAuthStateChanged(auth, cb);
};
export const google = () =>
  signInWithPopup(configured(), new GoogleAuthProvider());
export const login = (email: string, password: string) =>
  signInWithEmailAndPassword(configured(), email, password);
export const forgot = (email: string) =>
  sendPasswordResetEmail(configured(), email);
export const reset = (code: string, password: string) =>
  confirmPasswordReset(configured(), code, password);
export const verify = (code: string) => applyActionCode(configured(), code);
export async function register(email: string, password: string) {
  const { user } = await createUserWithEmailAndPassword(
    configured(),
    email,
    password,
  );
  await sendEmailVerification(user);
}
export const resend = () => sendEmailVerification(configured().currentUser!);
export const logout = () => signOut(configured());
export const token = (refresh = false) =>
  configured().currentUser?.getIdToken(refresh);
