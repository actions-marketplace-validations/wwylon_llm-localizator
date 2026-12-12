package dev.llmlocalizator.idea;

import com.intellij.credentialStore.CredentialAttributes;
import com.intellij.credentialStore.CredentialAttributesKt;
import com.intellij.ide.BrowserUtil;
import com.intellij.ide.passwordSafe.PasswordSafe;
import com.intellij.ide.util.PropertiesComponent;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.fileEditor.OpenFileDescriptor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;
import com.intellij.openapi.vfs.LocalFileSystem;
import com.intellij.openapi.vfs.VirtualFile;
import com.intellij.openapi.wm.ToolWindowFactory;
import com.intellij.ui.components.JBList;
import com.intellij.ui.components.JBScrollPane;
import com.intellij.ui.components.JBTextArea;
import com.intellij.ui.content.ContentFactory;
import org.jetbrains.annotations.NotNull;

import javax.swing.DefaultListModel;
import javax.swing.JButton;
import javax.swing.JPanel;
import javax.swing.JSplitPane;
import java.awt.BorderLayout;
import java.awt.FlowLayout;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.nio.file.Path;
import java.util.List;

/** One panel: the hardcoded strings (double-click opens the line), status and validate output. */
public final class ToolWindow implements ToolWindowFactory {
    private static final CredentialAttributes TOKEN =
            new CredentialAttributes(CredentialAttributesKt.generateServiceName("LLM Localizator", "session token"));
    private static final String URL_KEY = "llmLocalizator.baseUrl";
    private static final String DEFAULT_URL = "http://127.0.0.1:8770";

    @Override
    public void createToolWindowContent(@NotNull Project project, @NotNull com.intellij.openapi.wm.ToolWindow window) {
        DefaultListModel<Client.Hit> model = new DefaultListModel<>();
        JBList<Client.Hit> list = new JBList<>(model);
        JBTextArea output = new JBTextArea("Start `llm-localizator web`, press \"Server…\" and paste its session token.");
        output.setEditable(false);

        list.addMouseListener(new MouseAdapter() {
            @Override
            public void mouseClicked(MouseEvent event) {
                if (event.getClickCount() == 2 && list.getSelectedValue() != null) {
                    open(project, list.getSelectedValue(), output);
                }
            }
        });

        JPanel buttons = new JPanel(new FlowLayout(FlowLayout.LEFT));
        button(buttons, "Hardcoded strings", () -> run(project, output, (client, name) -> {
            List<Client.Hit> hits = client.hardcoded(name);
            ApplicationManager.getApplication().invokeLater(() -> {
                model.clear();
                hits.forEach(model::addElement);
            });
            return hits.size() + " hardcoded string(s). Double-click one to open it.";
        }));
        button(buttons, "Previous", () -> step(project, list, -1, output));
        button(buttons, "Next", () -> step(project, list, 1, output));
        button(buttons, "Status", () -> run(project, output, (client, name) -> client.report("status", name)));
        button(buttons, "Validate", () -> run(project, output, (client, name) -> client.report("validate", name)));
        button(buttons, "Review UI", () -> BrowserUtil.browse(baseUrl()));
        button(buttons, "Server…", () -> configure(project, output));

        JSplitPane split = new JSplitPane(JSplitPane.VERTICAL_SPLIT, new JBScrollPane(list), new JBScrollPane(output));
        split.setResizeWeight(0.7);
        JPanel panel = new JPanel(new BorderLayout());
        panel.add(buttons, BorderLayout.NORTH);
        panel.add(split, BorderLayout.CENTER);
        window.getContentManager().addContent(ContentFactory.getInstance().createContent(panel, "", false));
    }

    private static void button(JPanel panel, String label, Runnable action) {
        JButton button = new JButton(label);
        button.addActionListener(event -> action.run());
        panel.add(button);
    }

    private static String baseUrl() {
        return PropertiesComponent.getInstance().getValue(URL_KEY, DEFAULT_URL);
    }

    private static void configure(Project project, JBTextArea output) {
        String url = Messages.showInputDialog(project, "Server address (loopback only):", "LLM Localizator", null, baseUrl(), null);
        if (url == null) {
            return;
        }
        String token = Messages.showPasswordDialog(project, "Session token printed by `llm-localizator web`:",
                "LLM Localizator", null);
        PropertiesComponent.getInstance().setValue(URL_KEY, url.trim(), DEFAULT_URL);
        if (token != null && !token.isBlank()) {
            ApplicationManager.getApplication().executeOnPooledThread(
                    () -> PasswordSafe.getInstance().setPassword(TOKEN, token.trim()));
        }
        output.setText("Server settings saved.");
    }

    private interface Call {
        String apply(Client client, String projectName) throws Exception;
    }

    private static void run(Project project, JBTextArea output, Call call) {
        output.setText("Working…");
        ApplicationManager.getApplication().executeOnPooledThread(() -> {
            String result;
            try {
                String token = PasswordSafe.getInstance().getPassword(TOKEN);
                if (token == null) {
                    result = "Set the session token first (Server…).";
                } else {
                    Client client = new Client(baseUrl(), token);
                    result = call.apply(client, client.projectFor(project.getBasePath()));
                }
            } catch (Exception e) {
                result = "Cannot reach " + baseUrl() + ". Is `llm-localizator web` running? (" + e.getMessage() + ")";
            }
            String text = result;
            ApplicationManager.getApplication().invokeLater(() -> output.setText(text));
        });
    }

    private static void step(Project project, JBList<Client.Hit> list, int direction, JBTextArea output) {
        int size = list.getModel().getSize();
        if (size == 0) {
            return;
        }
        int current = list.getSelectedIndex();
        int next = current < 0 ? (direction > 0 ? 0 : size - 1) : Math.floorMod(current + direction, size);
        list.setSelectedIndex(next);
        list.ensureIndexIsVisible(next);
        open(project, list.getSelectedValue(), output);
    }

    private static void open(Project project, Client.Hit hit, JBTextArea output) {
        String base = project.getBasePath();
        VirtualFile file = base == null ? null : LocalFileSystem.getInstance().findFileByNioFile(Path.of(base, hit.file()));
        if (file == null) {
            output.setText("Cannot find " + hit.file() + " in this project.");
            return;
        }
        new OpenFileDescriptor(project, file, Math.max(0, hit.line() - 1), 0).navigate(true);
    }
}
