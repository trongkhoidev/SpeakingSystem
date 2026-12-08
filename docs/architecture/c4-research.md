# Nghiên cứu C4: phạm vi và quy tắc sơ đồ kiến trúc

> Kiểm tra nguồn: 2026-11-04.<br>
> Phạm vi: hướng dẫn chính thức tại c4model.com; tài liệu này không xác nhận kiến trúc hiện tại của SpeakingSystem.

## Kết luận và phạm vi đề xuất

C4 gồm bốn mức cấu trúc tĩnh: System Context, Container, Component và Code. Không cần vẽ đủ bốn mức; Context và Container thường đủ cho đa số nhóm phát triển. Landscape, Dynamic và Deployment là các loại sơ đồ bổ trợ. [Nguồn: Diagrams](https://c4model.com/diagrams)

Đề xuất biên soạn tài liệu cho dự án theo thứ tự sau; đây là lựa chọn tài liệu, chưa phải kết luận về cấu trúc repository:

1. **Context** để thống nhất ranh giới và người dùng của hệ thống.
2. **Container** để thể hiện các ứng dụng, nơi lưu dữ liệu và quan hệ giao tiếp đã được kiểm chứng.
3. **Deployment** cho từng môi trường có bằng chứng cấu hình.
4. **Component** cho container cần giải thích sâu hơn; **Dynamic** cho một vài luồng phức tạp.
5. **Landscape** khi cần đặt dự án vào danh mục nhiều hệ thống; **Code** chỉ khi chi tiết triển khai giúp giải thích một thành phần quan trọng.

Lựa chọn này vận dụng khuyến nghị chính thức: Context và Container được khuyến nghị cho mọi nhóm; Deployment được khuyến nghị; Component và Dynamic cần dùng có chọn lọc; Code thường không cần trong tài liệu sống lâu. [Context](https://c4model.com/diagrams/system-context), [Container](https://c4model.com/diagrams/container), [Deployment](https://c4model.com/diagrams/deployment), [Component](https://c4model.com/diagrams/component), [Dynamic](https://c4model.com/diagrams/dynamic), [Code](https://c4model.com/diagrams/code)

## Phân biệt bốn mức cấu trúc tĩnh

| Mức | Phạm vi được phóng vào | Nội dung chính | Độc giả |
|---|---|---|---|
| **C1 — System Context** | Một software system | Hệ thống đang xét, con người và các hệ thống kết nối trực tiếp; tập trung vào vai trò và quan hệ, không vào công nghệ/giao thức | Cả kỹ thuật và phi kỹ thuật. [Nguồn](https://c4model.com/diagrams/system-context) |
| **C2 — Container** | Một software system | Các container bên trong, trách nhiệm, công nghệ chính và cách giao tiếp; có thể thêm người/hệ thống kết nối trực tiếp | Kiến trúc sư, lập trình viên, vận hành và hỗ trợ. [Nguồn](https://c4model.com/diagrams/container) |
| **C3 — Component** | Một container | Các component, trách nhiệm và chi tiết công nghệ; thêm container, người hoặc hệ thống liên quan | Kiến trúc sư và lập trình viên. Chỉ vẽ khi có giá trị; cân nhắc sinh tự động. [Nguồn](https://c4model.com/diagrams/component) |
| **C4 — Code** | Một component | Lớp, interface, hàm, bảng dữ liệu hoặc phần tử mã liên quan; có thể dùng UML/ERD | Kiến trúc sư và lập trình viên. Nên sinh bằng công cụ và chỉ giữ chi tiết cần giải thích. [Nguồn](https://c4model.com/diagrams/code) |

**Software system** là mức trừu tượng cao nhất, cung cấp giá trị cho người dùng. Quyền sở hữu và trách nhiệm của nhóm là một gợi ý xác định ranh giới; tên sản phẩm hay một repository không tự động quyết định ranh giới đó. [Nguồn: Software system](https://c4model.com/abstractions/software-system)

**Container trong C4** là ứng dụng hoặc nơi lưu dữ liệu, tức ranh giới runtime. Nó không đồng nghĩa Docker container. Ứng dụng phía trình duyệt và phía máy chủ có thể là hai container dù được đóng gói cùng nhau. Database schema hoặc bucket thuộc trách nhiệm hệ thống có thể là container dù được dịch vụ bên ngoài vận hành. [Nguồn: Container abstraction](https://c4model.com/abstractions/container)

**Component trong C4** là nhóm chức năng liên quan sau một interface rõ ràng; các component trong một container cùng không gian tiến trình và không triển khai độc lập. Thư mục, package hoặc module không mặc nhiên tương ứng một component: cần căn cứ chức năng và interface. [Nguồn: Component abstraction](https://c4model.com/abstractions/component)

## Ba loại sơ đồ bổ trợ

### System landscape

Landscape là bản đồ con người và các hệ thống trong phạm vi tổ chức/phòng ban. Khác Context, nó không lấy một hệ thống cụ thể làm trung tâm. Hữu ích khi quản lý nhiều hệ thống; không phải một mức phóng sâu hơn C1. [Nguồn: System landscape](https://c4model.com/diagrams/system-landscape)

### Dynamic

Dynamic diễn tả cách các phần tử trong mô hình tĩnh phối hợp khi chạy để thực hiện một use case hoặc tính năng. Có thể chọn system, container hoặc component làm phần tử và dùng tương tác đánh số để biểu thị thứ tự. Kiểu collaboration và sequence thể hiện cùng thông tin; chỉ nên dùng cho mẫu tương tác đáng chú ý hoặc luồng phức tạp. [Nguồn: Dynamic](https://c4model.com/diagrams/dynamic)

### Deployment

Deployment ánh xạ **instance** của system/container lên hạ tầng trong **một môi trường triển khai**. Node có thể lồng nhau, đại diện máy vật lý, máy ảo, PaaS, Docker hoặc môi trường thực thi; có thể thêm DNS, load balancer và firewall. Đây là góc nhìn hạ tầng cho độc giả kỹ thuật. [Nguồn: Deployment](https://c4model.com/diagrams/deployment)

Container mô tả kiến trúc logic và giao tiếp; clustering, replication, failover hay load balancing thường thuộc Deployment và có thể khác giữa production, staging và development. [Nguồn: Container diagram — Notes](https://c4model.com/diagrams/container)

## Quy ước trình bày

C4 không bắt buộc một ký pháp hoặc công cụ cụ thể. Mỗi sơ đồ nên có:

- Tiêu đề ghi loại và phạm vi; chú giải hình, màu, nét và viết tắt.
- Phần tử ghi rõ loại, trách nhiệm ngắn; container/component ghi công nghệ.
- Mũi tên một chiều với nhãn cụ thể khớp chiều và ý nghĩa.
- Quan hệ giữa container ghi giao thức/công nghệ.
- Màu nhất quán, vẫn đọc được khi in đơn sắc hoặc với người khó phân biệt màu.

Sơ đồ cần phần lớn tự giải thích được khi đọc riêng. [Nguồn: Notation](https://c4model.com/diagrams/notation)

## Checklist trước khi công bố

Checklist dưới đây rút gọn từ checklist chính thức:

- Có tiêu đề, loại sơ đồ, phạm vi và chú giải rõ ràng?
- Mỗi phần tử có tên, mức trừu tượng, trách nhiệm và công nghệ phù hợp?
- Mọi viết tắt, màu, hình, icon, kiểu viền và kích thước đều có nghĩa rõ?
- Mỗi mũi tên có nhãn mô tả ý định đúng với chiều quan hệ?
- Công nghệ/giao thức quan hệ được giải thích khi cần?

[Nguồn: Software architecture diagram review checklist](https://c4model.com/diagrams/checklist)

Khi áp dụng cho SpeakingSystem, đề xuất bổ sung kiểm tra bằng chứng: mỗi phần tử và quan hệ cần truy về mã, cấu hình hoặc tài liệu đã xác minh; thông tin chưa rõ phải được ghi là chưa xác minh. Đây là quy trình đề xuất của tài liệu nghiên cứu, không phải một quy tắc bổ sung do C4 quy định.

## Đối chiếu sau render — 2026-11-04

Rà lại 8 view với [notation](https://c4model.com/diagrams/notation), [checklist](https://c4model.com/diagrams/checklist) và hướng dẫn từng loại sơ đồ. C4 độc lập ký pháp: hình mẫu là ví dụ về mức trừu tượng và thông tin, không phải mẫu pixel hoặc bảng màu bắt buộc. Bố cục tầng và đường ngang/dọc là quyết định trình bày của bộ tài liệu này.

Các điểm phát hiện và đã sửa:

- Nhãn chỉ có `Rxx` buộc người đọc tra bảng để hiểu mũi tên. Thêm động từ ngắn trực tiếp trên đường nối, giữ bảng cho mô tả đầy đủ và công nghệ.
- Answer Assessment trước đây dễ bị hiểu vừa là một component vừa chứa nhiều component. View 08 giờ ghi rõ đây là nhóm thu gọn các component được mở trong view 10; Recording Storage là component dùng chung ngoài nhóm. Cả hai view vẫn có phạm vi Backend API. [Component scope](https://c4model.com/diagrams/component)
- Code view giờ lấy Assessment Orchestrator làm component trong phạm vi, các lớp khác là cộng tác hoặc kiểu kết quả; thêm chú giải UML và Python. [Code scope](https://c4model.com/diagrams/code)
- Bổ sung công nghệ chung cho các component có nhãn tên file/class; giải thích viết tắt, hình, icon, viền và kích thước trong ảnh. Màu AI provider và learner trong sequence khớp legend.
- Dynamic dùng sequence và số bước là ký pháp được C4 chấp nhận. Deployment giữ instance/container, node lồng nhau và một môi trường cấu hình có căn cứ; không suy diễn trạng thái production. [Dynamic](https://c4model.com/diagrams/dynamic), [Deployment](https://c4model.com/diagrams/deployment)

Việc đối chiếu bao gồm nguồn PlantUML, ảnh xuất và quan hệ tham chiếu; không chỉ so hình minh họa. Đường nối vuông góc không đảm bảo mọi cạnh đều không giao nhau trong view có nhiều quan hệ; nhãn ngắn và bảng tham chiếu giúp truy vết các đường này.
