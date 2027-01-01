import { useTranslations } from "next-intl";
import { RegisterForm } from "@/components/auth/RegisterForm";

export default function RegisterPage() {
  const t = useTranslations("shop.auth.register");

  return (
    <section aria-labelledby="register-heading">
      <h1 id="register-heading">{t("title")}</h1>
      <RegisterForm />
    </section>
  );
}
