export const token = () => localStorage.getItem("test-user");
export const observe = (cb: (u: unknown) => void) => {
  const uid = token();
  cb(uid ? { uid } : null);
};
export const logout = () => {
  localStorage.clear();
  location.reload();
};
export const login = () => {
  throw Error("Use the browser test fixture");
};
export const google = login,
  forgot = login,
  register = login,
  verify = login,
  reset = login,
  resend = login;
