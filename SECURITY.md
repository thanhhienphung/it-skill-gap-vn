# Security Policy

This repository holds research code. It does not run a service. It still handles two sensitive things: **access tokens** for model downloads and **job postings** that may contain personal data.

## Rules for users

1. **Never put a token or password in the code, a notebook or a commit.** Store it in an environment variable or in the secret store of your notebook platform (for example Google Colab Secrets).
2. **Give the smallest permission you need.** A read-only Hugging Face token is enough to download PhoBERT-base-v2.
3. **Keep personal data out.** Contact details are removed from job postings before storage. Do not add raw postings to the repository.
4. **If a token leaks** (for example, it was pushed by mistake): revoke it right away, create a new one, and remove it from the Git history.

## Report a problem

If you find a security or privacy problem (for example, a file that leaks a secret or personal data), please **do not open a public issue**. Use GitHub's [private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability) on this repository instead.
