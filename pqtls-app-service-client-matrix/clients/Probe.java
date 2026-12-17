import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

public class Probe {
    public static void main(String[] args) throws Exception {
        String host = args[0];
        System.out.println("java " + System.getProperty("java.version") + " | " + System.getProperty("java.vendor"));
        try (SSLSocket socket = (SSLSocket) SSLSocketFactory.getDefault().createSocket(host, 443)) {
            socket.setSoTimeout(20000);
            socket.startHandshake();
            System.out.println("result: " + socket.getSession().getProtocol() + " " + socket.getSession().getCipherSuite());
        }
    }
}
