using System.Diagnostics;
using System.Security;

namespace TechQuestInstaller;

internal sealed partial class InstallerForm
{
    private string SelectedProfile()
    {
        if (string.IsNullOrWhiteSpace(location.Text)) throw new IOException("Выберите папку TechQuest.");
        string root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(location.Text));
        string vanilla = Path.GetFullPath(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), ".minecraft"));
        if (root.Equals(vanilla, StringComparison.OrdinalIgnoreCase) ||
            root.StartsWith(vanilla + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) ||
            root == Path.GetPathRoot(root))
            throw new SecurityException("Выберите отдельную папку TechQuest.");
        LauncherPaths.RejectLinks(root);
        LauncherPaths.RejectLinks(Path.Combine(root, "mods"));
        return root;
    }

    private void RefreshProfileStatus()
    {
        install.Enabled = playOfficial.Enabled = verifyIntegrity.Enabled = rollback.Enabled = applyUpdate.Enabled = false;
        checkUpdates.Enabled = !busy && !checkingRelease;
        downloadExe.Enabled = !busy && !checkingRelease && availableRelease is { } release &&
            ReleaseUpdates.IsNewer(release.VersionId, PackVersion);
        if (busy) return;
        try
        {
            string root = SelectedProfile();
            bool pending = TransactionalMods.HasPending(root);
            var state = TransactionalMods.GetInstalled(root);
            string mods = Path.Combine(root, "mods");
            bool legacy = Directory.Exists(mods) && Directory.EnumerateFileSystemEntries(mods).Any();
            profileBadge.Text = pending ? "Найдена прерванная установка." : state != null ?
                $"TechQuest {DisplayVersion(state.ReleaseTag)} · управляемых модов {state.Mods.Count}" :
                legacy ? "Найдена существующая папка модов." : "TechQuest ещё не установлен в этой папке.";
            install.Text = pending ? "Восстановить установку" : state != null ?
                ReleaseUpdates.IsNewer(PackVersion, state.ReleaseTag) ? "Обновить до " + PackVersion : "Проверить файлы" :
                legacy ? "Подключить или обновить" : "Установить TechQuest";
            install.Enabled = true;
            playOfficial.Enabled = !pending && (state != null || (legacy && IsManagedProfile(root)));
            verifyIntegrity.Enabled = !pending && state != null;
            rollback.Enabled = !pending && state != null && LauncherPaths.Exists(Path.Combine(root, ".techquest", "rollback.json"));
            applyUpdate.Enabled = !pending && state != null && availableRelease is { } update &&
                ReleaseUpdates.IsNewer(update.VersionId, state.ReleaseTag);
        }
        catch (Exception)
        {
            profileBadge.Text = "Папка недоступна или содержит небезопасные данные установки.";
        }
    }

    private static string DisplayVersion(string tag) =>
        ReleaseUpdates.TryVersion(tag, out var version) ? version.ToString() : tag;

    private async Task PrimaryActionAsync()
    {
        try
        {
            string root = SelectedProfile();
            if (TransactionalMods.HasPending(root)) { await RecoverSelectedAsync(); return; }
            if (TransactionalMods.GetInstalled(root) is { } state)
            {
                if (ReleaseUpdates.IsNewer(PackVersion, state.ReleaseTag))
                    await ApplyEmbeddedUpdateAsync();
                else await VerifyExistingAsync();
                return;
            }
            string mods = Path.Combine(root, "mods");
            if (Directory.Exists(mods) && Directory.EnumerateFileSystemEntries(mods).Any())
                await AdoptLegacyAsync(root);
            else await InstallAsync();
        }
        catch (Exception ex) { ShowLauncherError(ex); }
    }

    private async Task RecoverSelectedAsync()
    {
        try
        {
            if (!TransactionalMods.HasPending(SelectedProfile())) return;
            await RunOperationAsync((root, _, _) =>
            {
                TransactionalMods.RecoverPending(root);
                return Task.FromResult("Прерванная операция отменена. Предыдущие файлы восстановлены.");
            }, cancellable: false);
        }
        catch (Exception ex) { ShowLauncherError(ex); }
    }

    private async Task AdoptLegacyAsync(string root)
    {
        if (!Confirm("Проверить существующий профиль и подключить его к обновлениям? Закройте Minecraft. " +
            "Если это TechQuest 0.3.3.22, лаунчер обновит проверенные файлы до встроенной версии и сохранит копию для отката. " +
            "Сторонние файлы останутся в папке.")) return;
        if (LauncherPaths.Exists(Path.Combine(root, ".techquest-backup-rotation")))
        {
            if (!Confirm("Найдена прерванная ротация резервной копии. Сохранить её в отдельную папку?")) return;
            PreserveInterruptedRotation(root);
        }
        await RunOperationAsync(async (path, token, updates) =>
        {
            using var stream = GetEmbeddedPack();
            var embedded = ReleaseUpdates.ParsePack(stream, requireFirstParty: true);
            var baseline = TransactionalMods.MatchLegacyBaseline(path, embedded);
            int count = await TransactionalMods.ApplyPackAsync(path, embedded, "embedded-" + embedded.VersionId,
                updates, token, initial: true, legacyBaseline: baseline);
            return $"Профиль подключён. Обновлено или восстановлено файлов: {count}.";
        });
    }

    private async Task ApplyEmbeddedUpdateAsync()
    {
        if (!Confirm("Обновить сборку до " + PackVersion + "? Закройте Minecraft.")) return;
        await RunOperationAsync(async (root, token, updates) =>
        {
            using var stream = GetEmbeddedPack();
            var pack = ReleaseUpdates.ParsePack(stream, requireFirstParty: true);
            int count = await TransactionalMods.ApplyPackAsync(root, pack, "embedded-" + pack.VersionId,
                updates, token, requireNewer: true);
            return $"Установлена версия {pack.VersionId}. Обновлено файлов: {count}.";
        });
    }

    private Task VerifyExistingAsync() => RunOperationAsync((root, _, updates) =>
    {
        var state = TransactionalMods.GetInstalled(root) ?? throw new IOException("Установка не распознана.");
        updates.Report("Проверяем SHA-512 управляемых JAR…");
        foreach (var mod in state.Mods) ReleaseUpdates.VerifyFile(Path.Combine(root, "mods", mod.Name), mod);
        return Task.FromResult($"Проверено файлов: {state.Mods.Count}. Контрольные суммы совпали.");
    }, cancellable: false);

    private Task RepairMissingAsync() => RunOperationAsync(async (root, token, updates) =>
    {
        using var embedded = GetEmbeddedPack();
        int count = await TransactionalMods.RestoreMissingFromEmbeddedAsync(root, embedded, updates, token);
        return $"Восстановлено отсутствующих файлов: {count}.";
    });

    private async Task CheckForUpdatesAsync()
    {
        if (busy || checkingRelease) return;
        checkingRelease = true;
        availableRelease = null;
        previewUpdates.Enabled = false;
        RefreshProfileStatus();
        try
        {
            releaseStatus.Text = "Проверяем подписанные релизы GitHub…";
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(30));
            availableRelease = await ReleaseUpdates.CheckAsync(previewUpdates.Checked, timeout.Token);
            releaseStatus.Text = availableRelease is { } update ?
                $"Проверен релиз {update.VersionId}. Текущий лаунчер {PackVersion}." :
                "Подписанные релизы этой сборки пока отсутствуют.";
        }
        catch (Exception ex)
        {
            releaseStatus.Text = ex is HttpRequestException or OperationCanceledException ?
                "GitHub недоступен. Повторите проверку позже." :
                "Релиз отклонён. Подпись, список файлов или метаданные не прошли проверку.";
        }
        finally
        {
            checkingRelease = false;
            previewUpdates.Enabled = !busy;
            RefreshProfileStatus();
        }
    }

    private async Task ApplyUpdateAsync()
    {
        if (availableRelease is not { } release || !Confirm("Установить подписанную версию " + release.VersionId +
            "? Закройте Minecraft. Изменятся только управляемые файлы модов.")) return;
        await RunOperationAsync(async (root, token, updates) =>
        {
            TransactionalMods.RecoverPending(root);
            updates.Report("Скачиваем и проверяем подписанный пакет…");
            var bytes = await ReleaseUpdates.DownloadPackAsync(release, token);
            int count = await TransactionalMods.UpdateAsync(root, release, bytes, updates, token);
            return $"Установлена версия {release.VersionId}. Обновлено файлов: {count}.";
        });
    }

    private async Task RollbackAsync()
    {
        if (!Confirm("Восстановить предыдущую версию управляемых модов? Закройте Minecraft. Состояние миров сохраняется на текущий момент.")) return;
        await RunOperationAsync(async (root, token, updates) =>
        {
            int count = await TransactionalMods.RollbackAsync(root, updates, token);
            return $"Откат завершён. Восстановлено файлов: {count}.";
        });
    }

    private async Task DownloadNewInstallerAsync()
    {
        if (availableRelease is not { } release || !ReleaseUpdates.IsNewer(release.VersionId, PackVersion)) return;
        await RunOperationAsync(async (_, token, updates) =>
        {
            updates.Report("Скачиваем EXE и сверяем SHA-256 и SHA-512…");
            string path = await ReleaseUpdates.DownloadInstallerAsync(release, baseDir, token);
            return "Проверенный EXE сохранён. Для запуска откройте его вручную: " + path;
        }, requiresProfile: false);
    }

    private bool Confirm(string prompt) => MessageBox.Show(this, prompt, "TechQuest Launcher",
        MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) == DialogResult.Yes;

    private void ShowLauncherError(Exception ex)
    {
        string description = ex switch
        {
            SecurityException => "Файлы или профиль не прошли проверку безопасности.",
            UnauthorizedAccessException => "Нет доступа к файлам выбранного профиля.",
            HttpRequestException => "Загрузка не удалась. Проверьте соединение и доступность источника.",
            _ => "Операция остановлена. Проверьте выбранную папку и состояние файлов."
        };
        status.Text = description;
        MessageBox.Show(this, description + "\n\n" + ex.Message, "TechQuest Launcher",
            MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }

    private async Task RunOperationAsync(Func<string, CancellationToken, IProgress<string>, Task<string>> operation,
        bool cancellable = true, bool requiresProfile = true)
    {
        if (busy) return;
        try
        {
            string root = requiresProfile ? SelectedProfile() : "";
            using var source = new CancellationTokenSource();
            cancellation = source;
            SetBusy(true, cancellable);
            progress.Style = ProgressBarStyle.Marquee;
            status.Text = "Проверяем файлы…";
            var updates = new Progress<string>(value => { if (busy) status.Text = value; });
            status.Text = await Task.Run(() => operation(root, source.Token, updates));
        }
        catch (OperationCanceledException) { status.Text = "Операция отменена. Установленные файлы сохранены."; }
        catch (Exception ex) { ShowLauncherError(ex); }
        finally
        {
            cancellation = null;
            progress.Style = ProgressBarStyle.Continuous;
            SetBusy(false, false);
        }
    }

    private void LaunchMinecraftOfficially()
    {
        string[] paths =
        {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                "Minecraft Launcher", "MinecraftLauncher.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                "Minecraft Launcher", "MinecraftLauncher.exe")
        };
        string? executable = paths.FirstOrDefault(File.Exists);
        if (executable is null)
        {
            MessageBox.Show(this,
                "Запустите установленный официальный Minecraft Launcher через меню «Пуск».\n" +
                "В Minecraft Launcher выберите профиль NeoForge 21.1.264 и укажите папку этой сборки " +
                "в поле Game Directory:\n\n" + Path.GetFullPath(location.Text) + "\n\n" +
                "Для игры требуется купленная Minecraft Java Edition и вход в Microsoft.",
                "Официальный Minecraft Launcher",
                MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        try
        {
            Process.Start(new ProcessStartInfo(executable) { UseShellExecute = true });
            status.Text = "Открыт официальный Minecraft Launcher. Выберите профиль NeoForge 21.1.264.";
        }
        catch
        {
            MessageBox.Show(this, "Не удалось открыть Minecraft Launcher автоматически. " +
                "Запустите его через меню «Пуск». Никакие учётные данные не требуются в TechQuest.",
                "Minecraft Launcher", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
    }
}
