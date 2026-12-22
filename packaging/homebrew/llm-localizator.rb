class LlmLocalizator < Formula
  include Language::Python::Virtualenv

  desc "Local-LLM localisation: translate, validate and scan message catalogues"
  homepage "https://github.com/wwylon/llm-localizator"
  url "https://files.pythonhosted.org/packages/68/c0/ef9a004e0fd9b2442dd256c275a83a24e06e9d85970bc952ba556980a07c/llm_localizator-0.6.10.tar.gz"
  sha256 "2995b8ba0a76301b9d887dfa91fb538430dfd135e4e046e2c9e5933fce1a7d20"
  license "MIT"

  depends_on "python@3.12"

  resource "pyyaml" do
    url "https://files.pythonhosted.org/packages/76/b8/c0b780928e2fb1c87e9e375818c6f121da2398b071012d1747be300b83f4/pyyaml-6.0.4.tar.gz"
    sha256 "e24bf71af8a432d7808fabff134d38dfe16d3cbb41f2873bb4b1e42422de0a1a"
  end

  resource "tomlkit" do
    url "https://files.pythonhosted.org/packages/c9/85/4a7c68111c057a6498f5bc721ef93b388b420bb31d7020759f18a5f0c2ec/tomlkit-0.15.3.tar.gz"
    sha256 "b3c3020ec1a4bd469d12e31fb4da938e7f6ba758cdbec3fd9047db63120eaf81"
  end

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/llm-localizator --version")
  end
end
