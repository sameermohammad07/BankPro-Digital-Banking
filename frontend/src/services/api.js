import axios from "axios";
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api",
  timeout: 12000,
});
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("bankpro.access");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
api.interceptors.response.use(
  (r) => r,
  async (error) => {
    const original = error.config;
    if (
      error.response?.status === 401 &&
      !original._retry &&
      localStorage.getItem("bankpro.refresh")
    ) {
      original._retry = true;
      try {
        const { data } = await axios.post(
          `${api.defaults.baseURL}/auth/refresh/`,
          { refresh: localStorage.getItem("bankpro.refresh") },
        );
        localStorage.setItem("bankpro.access", data.access);
        if (data.refresh) localStorage.setItem("bankpro.refresh", data.refresh);
        original.headers.Authorization = `Bearer ${data.access}`;
        return api(original);
      } catch {
        localStorage.removeItem("bankpro.access");
        localStorage.removeItem("bankpro.refresh");
      }
    }
    return Promise.reject(error);
  },
);
export default api;
export const messageOf = (e) =>
  e.response?.data?.detail ||
  Object.values(e.response?.data || {})
    .flat()
    .join(" ") ||
  "Could not connect to the BankPro API. Check that the backend is running.";
