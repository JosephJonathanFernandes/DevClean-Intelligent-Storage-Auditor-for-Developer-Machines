class Devclean < Formula
  desc "Intelligent storage auditor for developer machines"
  homepage "https://github.com/JosephJonathanFernandes/DevClean"
  url "https://github.com/JosephJonathanFernandes/DevClean/archive/refs/tags/v1.0.0.tar.gz"
  version "1.0.0"
  sha256 "REPLACE_WITH_ACTUAL_SHA256"  # run: brew fetch --force devclean
  license "MIT"

  depends_on "python@3.10"

  def install
    # DevClean is a pure-Python package published on PyPI as `devclean-cli`.
    # Install it into Homebrew's prefix without pulling runtime dependencies
    # here (they are declared in pyproject.toml and resolved by pip).
    system "python3", "-m", "pip", "install", "--no-deps", "--prefix=#{prefix}", "."

    # Pip drops console-script entry points (e.g. `devclean`) into prefix/bin;
    # move them into Homebrew's bin so they are on PATH.
    bin.install Dir["#{prefix}/bin/*"]

    # Rewrite shebangs so the `devclean` CLI resolves to Homebrew's Python
    # instead of the system Python.
    Dir["#{bin}/*"].each do |path|
      next unless File.file?(path) && File.executable?(path)
      content = File.read(path)
      next unless content.start_with?("#!")
      lines = content.lines
      lines[0] = "#!/usr/bin/env python3\n"
      File.write(path, lines.join)
    end
  end

  def caveats
    <<~EOS
      DevClean has been installed as a Python package. Run `devclean --help` to get started.
      Python version required: 3.10+
    EOS
  end

  test do
    system "#{bin}/devclean", "--help"
  end
end
